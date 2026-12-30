"""A QR code, drawn by the app itself: a web address your phone's camera can read.

Follows the published standard (ISO 18004): bytes, middling error correction ("M"), up to 213
letters. `svg(text)` is the picture.
"""

# For versions 1 to 10 with error correction M: (check bytes in each block, how many blocks)
CHECKS = {1: (10, 1), 2: (16, 1), 3: (26, 1), 4: (18, 2), 5: (24, 2), 6: (16, 4), 7: (18, 4), 8: (22, 4), 9: (22, 5), 10: (26, 5)}
ALIGN = {1: (), 2: (6, 18), 3: (6, 22), 4: (6, 26), 5: (6, 30), 6: (6, 34), 7: (6, 22, 38), 8: (6, 24, 42), 9: (6, 26, 46), 10: (6, 28, 50)}


def _room(version):
    """How many bytes fit in a code of this size, checks and all."""
    side = version * 4 + 17
    n = side * side - 3 * 64 - 2 * (side - 16) - 31             # corners, dotted lines, format and the dark dot
    k = len(ALIGN[version])
    if k:
        n -= (k * k - 3) * 25 - (k - 2) * 2 * 5                 # the small squares, where they don't sit on the dotted lines
    return (n - (36 if version >= 7 else 0)) // 8


def _times(a, b):
    out = 0
    for i in range(7, -1, -1):
        out = (out << 1) ^ ((out >> 7) * 0x11D)
        out ^= ((b >> i) & 1) * a
    return out


def _check_bytes(data, n):
    poly = [0] * (n - 1) + [1]
    root = 1
    for _ in range(n):
        for j in range(n):
            poly[j] = _times(poly[j], root) ^ (poly[j + 1] if j + 1 < n else 0)
        root = _times(root, 2)
    out = [0] * n
    for b in data:
        factor = b ^ out.pop(0)
        out.append(0)
        out = [x ^ _times(p, factor) for x, p in zip(out, poly)]
    return out


def _words(data):
    """(version, every byte in the order it's drawn)"""
    for version in CHECKS:
        each, blocks = CHECKS[version]
        total = _room(version)
        space = total - each * blocks
        if len(data) + (2 if version < 10 else 3) <= space:
            break
    else:
        raise ValueError("Too long for a QR code.")
    bits = "0100" + format(len(data), "08b" if version < 10 else "016b") + "".join(format(b, "08b") for b in data)
    bits += "0" * min(4, space * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [0xEC, 0x11] * space
    words = words[:space]
    short, longer = space // blocks, space % blocks              # the last few blocks have one byte more
    parts, at = [], 0
    for i in range(blocks):
        n = short + (i >= blocks - longer)
        parts.append(words[at:at + n])
        at += n
    checks = [_check_bytes(p, each) for p in parts]
    out = [p[i] for i in range(short + 1) for p in parts if i < len(p)]
    return version, out + [c[i] for i in range(each) for c in checks]


def matrix(text):
    """The code as rows of True (dark) and False."""
    version, words = _words(text.encode("utf-8"))
    side = version * 4 + 17
    grid, fixed = [[False] * side for _ in range(side)], [[False] * side for _ in range(side)]

    def put(x, y, dark):
        grid[y][x], fixed[y][x] = bool(dark), True

    for i in range(side):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (side - 4, 3), (3, side - 4)):
        for dx in range(-4, 5):
            for dy in range(-4, 5):
                if 0 <= cx + dx < side and 0 <= cy + dy < side:
                    put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    spots = ALIGN[version]
    for i, x in enumerate(spots):
        for j, y in enumerate(spots):
            if (i, j) in ((0, 0), (0, len(spots) - 1), (len(spots) - 1, 0)):
                continue
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    put(x + dx, y + dy, max(abs(dx), abs(dy)) != 1)
    if version >= 7:
        rest = version
        for _ in range(12):
            rest = (rest << 1) ^ ((rest >> 11) * 0x1F25)
        bits = version << 12 | rest
        for i in range(18):
            a, b = side - 11 + i % 3, i // 3
            put(a, b, bits >> i & 1)
            put(b, a, bits >> i & 1)

    def marks(mask):
        data = mask                                              # "M" is 00
        rest = data
        for _ in range(10):
            rest = (rest << 1) ^ ((rest >> 9) * 0x537)
        bits = (data << 10 | rest) ^ 0x5412
        bit = lambda i: bits >> i & 1
        for i in range(6):
            put(8, i, bit(i))
        put(8, 7, bit(6)); put(8, 8, bit(7)); put(7, 8, bit(8))
        for i in range(9, 15):
            put(14 - i, 8, bit(i))
        for i in range(8):
            put(side - 1 - i, 8, bit(i))
        for i in range(8, 15):
            put(8, side - 15 + i, bit(i))
        put(8, side - 8, True)

    marks(0)
    i, stream = 0, [w >> (7 - k) & 1 for w in words for k in range(8)]
    for right in range(side - 1, 0, -2):
        if right <= 6:
            right -= 1
        for v in range(side):
            for x in (right, right - 1):
                y = side - 1 - v if (right + 1) & 2 == 0 else v
                if not fixed[y][x] and i < len(stream):
                    grid[y][x] = bool(stream[i])
                    i += 1

    masks = (lambda x, y: (x + y) % 2, lambda x, y: y % 2, lambda x, y: x % 3, lambda x, y: (x + y) % 3, lambda x, y: (x // 3 + y // 2) % 2,
             lambda x, y: x * y % 2 + x * y % 3, lambda x, y: (x * y % 2 + x * y % 3) % 2, lambda x, y: ((x + y) % 2 + x * y % 3) % 2)
    best = None
    for m, test in enumerate(masks):
        plain = grid
        grid = [[c if fixed[y][x] else c ^ (test(x, y) == 0) for x, c in enumerate(row)] for y, row in enumerate(plain)]
        marks(m)
        cost = _ugly(grid)
        if best is None or cost < best[0]:
            best = cost, [row[:] for row in grid]
        grid = plain
    return best[1]


def _ugly(grid):
    """How hard a camera would find it; the mask that's easiest is used."""
    side, cost = len(grid), 0
    for rows in (grid, list(zip(*grid))):
        for row in rows:
            run, line = 1, "".join("1" if c else "0" for c in row)
            for a, b in zip(row, list(row[1:]) + [None]):
                if a == b:
                    run += 1
                else:
                    cost += run - 2 if run >= 5 else 0
                    run = 1
            for look in ("10111010000", "00001011101"):
                cost += 40 * sum(line.startswith(look, i) for i in range(side - 10))
    for y in range(side - 1):
        for x in range(side - 1):
            cost += 3 * (grid[y][x] == grid[y][x + 1] == grid[y + 1][x] == grid[y + 1][x + 1])
    dark = sum(map(sum, grid)) * 100 / side / side
    return cost + int(abs(dark - 50) / 5) * 10


def svg(text):
    """The picture: black on white whatever the theme, with the empty edge cameras need."""
    grid = matrix(text)
    side = len(grid) + 8
    path = "".join("M%d %dh1v1h-1z" % (x + 4, y + 4) for y, row in enumerate(grid) for x, c in enumerate(row) if c)
    return side, path
