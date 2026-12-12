import itertools
import math
import re
from functools import lru_cache

import agent_marks as am
from accent_lift import lift_of

SEEN_APART = 8.0

CVD = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}
CVD_LABEL = {"normal": "normal vision", "protan": "protanopia", "deutan": "deuteranopia", "tritan": "tritanopia"}


def _lin(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _gam(v):
    v = min(1.0, max(0.0, v))
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def _channels(hex_):
    return [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def _hex(rgb):
    return "#" + "".join(f"{round(_gam(v) * 255):02x}" for v in rgb)


def oklab(hex_):
    r, g, b = (_lin(v) for v in _channels(hex_))
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s)


def lch(hex_):
    L, a, b = oklab(hex_)
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def _rgb_of(L, C, h):
    a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
    l, m, s = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, (L - 0.0894841775 * a - 1.291485548 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s)


def hex_of(L, C, h):
    for _ in range(60):
        rgb = _rgb_of(L, C, h)
        if all(-0.0005 <= v <= 1.0005 for v in rgb):
            break
        C *= 0.97
    return _hex(_rgb_of(L, C, h))


def thread(a, b, t, bump=0.05):
    L1, C1, h1 = lch(a)
    L2, C2, h2 = lch(b)
    arc = (h2 - h1 + 540) % 360 - 180
    return hex_of(L1 + (L2 - L1) * t + bump * math.sin(math.pi * t), C1 + (C2 - C1) * t + 0.01 * math.sin(math.pi * t), (h1 + arc * t) % 360)


def accents():
    return list(am.PALETTE)


def accent(name):
    return am.COLOUR[name]


def lift(name):
    return lift_of(am.COLOUR[name])


def accent_of(hex_):
    return next(name for name, value in am.PALETTE if value == hex_)


def tone(hex_, theme):
    return am.mark_tone(hex_) if theme == "light" else hex_


def simulate(hex_, kind):
    if kind == "normal":
        return hex_
    lin = [_lin(v) for v in _channels(hex_)]
    return _hex([sum(row[i] * lin[i] for i in range(3)) for row in CVD[kind]])


def delta_e(a, b):
    A, B = oklab(a), oklab(b)
    return 100 * math.dist(A, B)


@lru_cache(maxsize=None)
def pair_table(theme, kind):
    bodies = [(name, tone(hexv, theme)) for name, hexv in am.PALETTE]
    seen = [(name, simulate(hexv, kind)) for name, hexv in bodies]
    pairs = [(seen[i][0], seen[j][0], delta_e(seen[i][1], seen[j][1])) for i in range(len(seen)) for j in range(i + 1, len(seen))]
    return sorted(pairs, key=lambda p: p[2])


def confusable(theme, kind, below=SEEN_APART):
    return [p for p in pair_table(theme, kind) if p[2] < below]


def _points(d):
    nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", d)]
    pts = [(nums[0], nums[1])]
    i = 2
    while i + 6 <= len(nums):
        x0, y0 = pts[-1]
        x1, y1, x2, y2, x3, y3 = nums[i:i + 6]
        for k in range(1, 9):
            t = k / 8
            u = 1 - t
            pts.append((u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3, u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3))
        i += 6
    return pts


def _raster(shape, n=64):
    pts = _points(am.outline(shape)["d"])
    scale = n / 100
    cells = set()
    for row in range(n):
        y = (row + 0.5) / scale
        xs = []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) / (y1 - y0) * (x1 - x0))
        xs.sort()
        for a, b in zip(xs[0::2], xs[1::2]):
            for col in range(math.ceil(a * scale - 0.5), math.floor(b * scale - 0.5) + 1):
                cells.add((row, col))
    return cells


@lru_cache(maxsize=None)
def silhouette_table():
    rasters = {shape: _raster(shape) for shape in am.SHAPE_ORDER}
    names = list(am.SHAPE_ORDER)
    pairs = [(names[i], names[j], len(rasters[names[i]] & rasters[names[j]]) / len(rasters[names[i]] | rasters[names[j]])) for i in range(len(names)) for j in range(i + 1, len(names))]
    return sorted(pairs, key=lambda p: -p[2])


SHAPE_OVERLAP = 0.85
VISIONS = ("normal", "protan", "deutan", "tritan")


@lru_cache(maxsize=None)
def _iou():
    table = {}
    for a, b, v in silhouette_table():
        table[(a, b)] = table[(b, a)] = v
    return table


@lru_cache(maxsize=None)
def _apart(theme, kind):
    table = {}
    for a, b, v in pair_table(theme, kind):
        table[(a, b)] = table[(b, a)] = v
    return table


def look_alike(first, second, theme="light"):
    (s1, a1), (s2, a2) = first, second
    if (s1, a1) == (s2, a2):
        return None
    overlap = 1.0 if s1 == s2 else _iou()[(s1, s2)]
    if overlap < SHAPE_OVERLAP:
        return None
    worst = min(VISIONS, key=lambda k: 0.0 if a1 == a2 else _apart(theme, k)[(a1, a2)])
    gap = 0.0 if a1 == a2 else _apart(theme, worst)[(a1, a2)]
    return (overlap, worst, gap) if gap < SEEN_APART else None


@lru_cache(maxsize=None)
def look_alike_counts(theme):
    pairs = [(s, n) for s in am.SHAPE_ORDER for n, _ in am.PALETTE]
    combos = list(itertools.combinations(pairs, 2))
    hits = [h for h in (look_alike(a, b, theme) for a, b in combos) if h]
    normal = [1 for (s1, a1), (s2, a2) in combos if (s1 == s2 or _iou()[(s1, s2)] >= SHAPE_OVERLAP) and (s1, a1) != (s2, a2) and (a1 == a2 or _apart(theme, "normal")[(a1, a2)] < SEEN_APART)]
    return len(combos), len(hits), len(normal)
