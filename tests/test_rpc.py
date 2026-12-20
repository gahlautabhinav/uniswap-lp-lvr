import random

import pytest

from lp_lvr import rpc


@pytest.mark.parametrize("missed_share", [0, 0.01, 0.3])
def test_last_blocks_at(monkeypatch, missed_share):
    rnd = random.Random(1)
    slots = [11 + 12 * i for i in range(5000) if i == 0 or rnd.random() >= missed_share]
    monkeypatch.setattr(rpc, "timestamps", lambda bs: [slots[b] for b in bs])
    targets = [rnd.randrange(11, slots[-1]) for _ in range(500)] + slots[:50]
    want = [max(i for i, t in enumerate(slots) if t <= ts) for ts in targets]
    assert rpc.last_blocks_at(targets, (0, 11), len(slots) - 1) == want


class Reply:
    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


def test_errors_are_retried_and_batches_are_put_in_order(monkeypatch):
    answers = iter([{"error": {"code": 1}}, {"id": 0, "result": "0x1"},
                    [{"id": 1, "result": "b"}], [{"id": 1, "result": "b"}, {"id": 0, "result": "a"}]])
    monkeypatch.setattr(rpc.time, "sleep", lambda s: None)
    monkeypatch.setattr(rpc._session, "post", lambda *a, **k: Reply(next(answers)))
    assert rpc.call("x", []) == "0x1"
    assert rpc.batch([("x", []), ("y", [])]) == ["a", "b"]


def test_gives_up_with_an_error(monkeypatch):
    monkeypatch.setattr(rpc.time, "sleep", lambda s: None)
    monkeypatch.setattr(rpc._session, "post", lambda *a, **k: Reply({"error": "no"}))
    with pytest.raises(rpc.RpcError):
        rpc.call("x", [])


@pytest.mark.parametrize("refuses", [True, False])
def test_get_logs_splits_until_nothing_is_cut_off(monkeypatch, refuses):
    chain = [b for b in range(100) for _ in range(700)]

    def post(url, json, timeout):
        q = json["params"][0]
        hit = [b for b in chain if int(q["fromBlock"], 16) <= b <= int(q["toBlock"], 16)]
        if len(hit) > 10_000 and refuses:
            return Reply({"error": {"code": -32005, "message": "query returned more than 10000 results."}})
        return Reply({"id": 0, "result": hit[:10_000]})

    monkeypatch.setattr(rpc._session, "post", post)
    assert rpc.get_logs([], [], 0, 99) == chain
