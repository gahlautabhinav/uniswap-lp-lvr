"""Pool event signatures, raw storage format and decoding. All amounts stay Python integers."""
import hashlib

SIGNATURES = {
    "Swap": "Swap(address,address,int256,int256,uint160,uint128,int24)",
    "Mint": "Mint(address,address,int24,int24,uint128,uint256,uint256)",
    "Burn": "Burn(address,int24,int24,uint128,uint256,uint256)",
    "Flash": "Flash(address,address,uint256,uint256,uint256,uint256)",
    "SetFeeProtocol": "SetFeeProtocol(uint8,uint8,uint8,uint8)",
}
# keccak-256 of the signatures (recomputed in tests/test_events.py)
TOPICS = {
    "Swap": "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67",
    "Mint": "0x7a53080ba414158be7ec69b987b5fb7d07dee101fe85488f0853ae16239d0bde",
    "Burn": "0x0c396cd989a39f4459b5fa1aed6a9a8dcdbc45908acfd67e028cd568da98982c",
    "Flash": "0xbdbdb71d7860376ba52b25a5028beea23581364a40522f6bcfb86bb1f2dca633",
    "SetFeeProtocol": "0x973d8d92bb299f4af6ce49b52a8adb85ae46b9f214c4c4fc06ac77401237b133",
}
NAME = {v: k for k, v in TOPICS.items()}

COLUMNS = ["block", "ts", "log_index", "tx_index", "tx_hash", "pool", "event", "topics", "data"]


def raw_row(log, pool_of):
    """One eth_getLogs entry as a storable row. Indexed topics and data are kept as raw bytes."""
    if log.get("removed"):
        raise ValueError("log was removed by a reorganisation")
    return (
        int(log["blockNumber"], 16),
        int(log["blockTimestamp"], 16),
        int(log["logIndex"], 16),
        int(log["transactionIndex"], 16),
        bytes.fromhex(log["transactionHash"][2:]),
        pool_of[log["address"].lower()],
        NAME[log["topics"][0]],
        bytes.fromhex("".join(t[2:] for t in log["topics"][1:])),
        bytes.fromhex(log["data"][2:]),
    )


def digest(rows):
    """Hash of the content, independent of the file format."""
    h = hashlib.sha256()
    for r in rows:
        h.update("|".join(x.hex() if isinstance(x, bytes) else str(x) for x in r).encode() + b"\n")
    return h.hexdigest()


def _words(b):
    if len(b) % 32:
        raise ValueError("length is not a multiple of 32 bytes")
    return [int.from_bytes(b[i:i + 32], "big") for i in range(0, len(b), 32)]


def _signed(x):
    return x - (1 << 256) if x >> 255 else x


def decode(event, topics, data):
    """Fields needed by the study. token0 is USDC (6 decimals), token1 is WETH (18 decimals)."""
    t, d = _words(topics), _words(data)
    if event == "Swap":
        a0, a1, sqrt_price, liquidity, tick = d
        return {"amount0": _signed(a0), "amount1": _signed(a1), "sqrt_price_x96": sqrt_price,
                "liquidity": liquidity, "tick": _signed(tick)}
    if event == "Mint":
        _, lower, upper = t
        _, amount, a0, a1 = d
        return {"lower": _signed(lower), "upper": _signed(upper), "amount": amount, "amount0": a0, "amount1": a1}
    if event == "Burn":
        _, lower, upper = t
        amount, a0, a1 = d
        return {"lower": _signed(lower), "upper": _signed(upper), "amount": amount, "amount0": a0, "amount1": a1}
    if event == "Flash":
        a0, a1, paid0, paid1 = d
        return {"amount0": a0, "amount1": a1, "paid0": paid0, "paid1": paid1}
    if event == "SetFeeProtocol":
        return dict(zip(("old0", "old1", "new0", "new1"), d))
    raise KeyError(event)


def usdc_per_eth(sqrt_price_x96):
    """The raw pool price is WETH units per USDC unit, so invert it and adjust for decimals (18 - 6)."""
    return 1e12 / (sqrt_price_x96 / 2**96) ** 2
