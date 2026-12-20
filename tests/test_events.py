import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from keccak import keccak  # noqa: E402

from lp_lvr.events import SIGNATURES, TOPICS, decode, digest, raw_row, usdc_per_eth  # noqa: E402

FIXTURE = json.loads((Path(__file__).parent / "fixtures/events_2024-12-02.json").read_text())


def fixture(event, pool):
    (r,) = [r for r in FIXTURE if r["event"] == event and r["pool"] == pool]
    return decode(event, bytes.fromhex(r["topics"]), bytes.fromhex(r["data"]))


def test_keccak_known_vector():
    assert keccak(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"


@pytest.mark.parametrize("name", SIGNATURES)
def test_topics(name):
    assert TOPICS[name] == "0x" + keccak(SIGNATURES[name].encode()).hex()


@pytest.mark.parametrize("sig,selector", [
    ("slot0()", "3850c7bd"), ("liquidity()", "1a686502"), ("feeGrowthGlobal0X128()", "f3058399"),
    ("feeGrowthGlobal1X128()", "46141319"), ("ticks(int24)", "f30dba93"), ("tickBitmap(int16)", "5339c296")])
def test_selectors(sig, selector):
    assert keccak(sig.encode())[:4].hex() == selector
    assert selector in (Path(__file__).parents[1] / "scripts/fetch_chain.py").read_text()


@pytest.mark.parametrize("pool,binance_close", [("005", 3713.94), ("030", 3708.71)])
def test_price_conversion_on_a_known_block(pool, binance_close):
    """Real swaps of 2024-12-02, outside the study windows, against the Binance trade just before the block."""
    s = fixture("Swap", pool)
    assert usdc_per_eth(s["sqrt_price_x96"]) == pytest.approx(binance_close, rel=0.004)
    # tick = floor(log_1.0001 of the raw price)
    assert s["tick"] == math.floor(2 * math.log(s["sqrt_price_x96"] / 2**96) / math.log(1.0001))
    # One token goes in and the other comes out, at about the pool price.
    assert s["amount0"] * s["amount1"] < 0
    assert -s["amount0"] / s["amount1"] * 1e12 == pytest.approx(binance_close, rel=0.008)


@pytest.mark.parametrize("pool,spacing", [("005", 10), ("030", 60)])
@pytest.mark.parametrize("event", ["Mint", "Burn"])
def test_mint_and_burn(event, pool, spacing):
    e = fixture(event, pool)
    assert e["lower"] < e["upper"] and e["lower"] % spacing == e["upper"] % spacing == 0
    assert 0 <= e["amount"] < 2**128


def word(x):
    return (x % 2**256).to_bytes(32, "big")


def test_signed_fields_and_remaining_events():
    s = decode("Swap", b"", b"".join(map(word, (-5, 7, 2**96, 9, -887272))))
    assert s == {"amount0": -5, "amount1": 7, "sqrt_price_x96": 2**96, "liquidity": 9, "tick": -887272}
    assert decode("Mint", b"".join(map(word, (1, -20, -10))), b"".join(map(word, (1, 2, 3, 4))))["lower"] == -20
    assert decode("Flash", b"", b"".join(map(word, (1, 2, 3, 4)))) == {"amount0": 1, "amount1": 2, "paid0": 3, "paid1": 4}
    assert decode("SetFeeProtocol", b"", b"".join(map(word, (0, 0, 4, 4)))) == {"old0": 0, "old1": 0, "new0": 4, "new1": 4}
    with pytest.raises(ValueError):
        decode("Flash", b"", b"\x00" * 33)


def test_raw_row_rejects_reorged_logs_and_digest_sees_every_field():
    log = {"blockNumber": "0x1", "blockTimestamp": "0xb", "logIndex": "0x2", "transactionIndex": "0x0", "removed": False,
           "transactionHash": "0x" + "11" * 32, "address": "0xAB", "topics": [TOPICS["Flash"]], "data": "0x" + "00" * 128}
    row = raw_row(log, {"0xab": "005"})
    assert row[:3] == (1, 11, 2) and row[5:7] == ("005", "Flash")
    with pytest.raises(ValueError):
        raw_row({**log, "removed": True}, {"0xab": "005"})
    for i in range(len(row)):
        changed = list(row)
        changed[i] = b"\x01" if isinstance(row[i], bytes) else "x"
        assert digest([tuple(changed)]) != digest([row])
