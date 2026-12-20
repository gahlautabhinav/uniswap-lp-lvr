"""Minimal JSON-RPC client: one call at a time, back-off on errors, no personal details sent."""
import time

import requests

MAIN = "https://rpc.mevblocker.io"
SECOND = "https://eth.drpc.org"

_session = requests.Session()
_session.headers["User-Agent"] = "python-client"


class RpcError(RuntimeError):
    pass


class TooManyResults(RpcError):
    pass


def _post(url, payload, timeout, tries=20):
    last = None
    for k in range(tries):
        try:
            r = _session.post(url, json=payload, timeout=timeout)
            out = r.json()
            replies = out if isinstance(out, list) else [out]
            n = len(payload) if isinstance(payload, list) else 1
            if len(replies) == n and all(x.get("result") is not None for x in replies):
                return out
            last = next((x.get("error") for x in replies if x.get("result") is None), "short batch")
            if "more than" in str(last):
                raise TooManyResults(f"{url}: {last}")
        except (requests.RequestException, ValueError) as e:
            last = type(e).__name__
        time.sleep(min(1.5 * (k + 1), 20))
    raise RpcError(f"{url}: {last}")


def call(method, params, url=MAIN, timeout=15):
    return _post(url, {"jsonrpc": "2.0", "id": 0, "method": method, "params": params}, timeout)["result"]


def batch(calls, url=MAIN, timeout=15, size=80):
    """calls: list of (method, params). Results come back in the same order."""
    out = []
    for i in range(0, len(calls), size):
        part = [{"jsonrpc": "2.0", "id": k, "method": m, "params": p} for k, (m, p) in enumerate(calls[i:i + size])]
        out += [r["result"] for r in sorted(_post(url, part, timeout), key=lambda r: r["id"])]
        time.sleep(0.1)
    return out


def get_logs(addresses, topics, first, last, url=MAIN):
    """All matching logs in [first, last]. The node refuses replies over 10,000 logs, so halve the range then."""
    query = {"address": addresses, "topics": [topics], "fromBlock": hex(first), "toBlock": hex(last)}
    try:
        logs = call("eth_getLogs", [query], url=url, timeout=40)
        if len(logs) < 10_000:
            return logs
    except TooManyResults:
        pass
    if first == last:
        raise RpcError(f"too many logs in block {first}")
    mid = (first + last) // 2
    return get_logs(addresses, topics, first, mid, url) + get_logs(addresses, topics, mid + 1, last, url)


def timestamps(blocks):
    return [int(h["timestamp"], 16) for h in batch([("eth_getBlockByNumber", [hex(b), False]) for b in blocks])]


def last_blocks_at(targets, anchor, head):
    """Last block with timestamp <= target, for many targets at once.

    anchor: a (block, timestamp) pair at or before every target; head: the newest block. Slots are 12 seconds apart and some are
    missed, so there are never more blocks than slots. That bounds the answer on both sides:
    a block at time t <= target is at most (target - t) // 12 blocks too early, and a block at time
    t > target is at most ceil((t - target) / 12) blocks too late.
    """
    low = [anchor] * len(targets)  # latest block known to be at or before the target
    high = [min(head, anchor[0] + (ts - anchor[1]) // 12) for ts in targets]  # no later block can be the answer
    while True:
        todo = [i for i in range(len(targets)) if low[i][0] < high[i]]
        if not todo:
            return [b for b, _ in low]
        tops = timestamps([high[i] for i in todo])
        late = []
        for i, t in zip(todo, tops):
            if t <= targets[i]:
                low[i] = (high[i], t)
                high[i] = min(head, high[i] + (targets[i] - t) // 12)
            else:
                down = high[i] + (targets[i] - t) // 12  # floor division rounds the step up
                high[i] -= 1
                if down > low[i][0]:
                    late.append((i, down))
        for (i, b), t in zip(late, timestamps([b for _, b in late])):
            low[i] = (b, t)
            high[i] = min(high[i], b + (targets[i] - t) // 12)
