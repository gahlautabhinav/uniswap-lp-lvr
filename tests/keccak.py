"""Plain keccak-256, only used to recompute the constants in the package."""
M = 2**64 - 1


def _rol(x, n):
    n %= 64
    return ((x << n) | (x >> (64 - n))) & M if n else x


def _permute(a):
    r = 1
    for _ in range(24):
        c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
        a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
        x, y = 1, 0
        cur = a[x][y]
        for t in range(24):
            x, y = y, (2 * x + 3 * y) % 5
            cur, a[x][y] = a[x][y], _rol(cur, (t + 1) * (t + 2) // 2)
        for y in range(5):
            row = [a[x][y] for x in range(5)]
            for x in range(5):
                a[x][y] = row[x] ^ ((~row[(x + 1) % 5]) & row[(x + 2) % 5])
        for j in range(7):
            r = ((r << 1) ^ ((r >> 7) * 0x71)) % 256
            if r & 2:
                a[0][0] ^= 1 << ((1 << j) - 1)
    return a


def keccak(data):
    p = bytearray(data) + b"\x01"
    p += b"\x00" * (-len(p) % 136)
    p[-1] |= 0x80
    a = [[0] * 5 for _ in range(5)]
    for i in range(0, len(p), 136):
        for k in range(17):
            a[k % 5][k // 5] ^= int.from_bytes(p[i + 8 * k:i + 8 * k + 8], "little")
        a = _permute(a)
    return b"".join(a[k % 5][k // 5].to_bytes(8, "little") for k in range(4))
