#!/usr/bin/env python3
"""Generate the profile page: ten SVGs in assets/ and the whole of README.md.

Build, from the repo root:

    uv run --with fonttools==4.69.1 python3 scripts/generate_profile.py

The output is static: commit README.md together with assets/.

Fonts: two system files in /usr/share/fonts/truetype/ubuntu/, neither of them committed here:

    UbuntuSans[wdth,wght].ttf
    UbuntuSansMono[wght].ttf

Both come from the Debian/Ubuntu package fonts-ubuntu (built against 0.869+git20240321-0ubuntu2),
under the Ubuntu Font Licence 1.0. Each file is pinned by SHA-256 below: a missing or different
file stops the build, and no other font is ever substituted.

Deterministic: no random numbers, no clock, no network. All copy is set in those two faces and
converted to paths. The name is drawn here from scratch.
Every build ends with a lint: graph truth, ring geometry, type floors at real GitHub column
widths, contrast, collisions, overruns, orphaned assets and weight. It exits 1 on any problem.
"""
import hashlib
import html
import math
import sys
from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
BUILD = "uv run --with fonttools==4.69.1 python3 scripts/generate_profile.py"

# ---------------------------------------------------------------- palette
BG = "#0a0c0c"       # plate
BG_LIFT = "#100f0d"  # warm lift under the origin (worst case for contrast)
EDGE = "#2c312f"     # plate border and hairlines
GRID2 = "#38403d"    # hop rings
BONE = "#ece6d6"
SOFT = "#c3bfb2"
MUTED = "#a09d92"
AMBER = "#ff8447"    # the change and everything it reaches
MINT = "#7ee0c0"     # tests

# ---------------------------------------------------------------- real GitHub column widths
# Measured on https://github.com/xtelos on 2026-12-01 (README content box, CSS px).
# Desktop windows carry a 15px scrollbar; a 393px phone measured 311, i.e. viewport - 82.
# Before any scrollbar: under 768px the column is viewport - 82, from 768 to 1011 it is
# viewport - 370, and from 1012 it is min(viewport, 1280) - 434.
BREAK = 1011                # <source media="(max-width: 1011px)"> serves the narrow art
WIDE_WORST = 563             # narrowest column that gets wide art (viewport 1012)
NARROW_WORST = 360 - 82      # narrowest column designed for (a 360px phone)
FULL = 846
SLIM = 420
HALF = 0.495                 # wide link plates take this share of the column each
PLATE = 419                  # their intrinsic width: 0.495 * 846, so never upscaled
FLOOR = 19                   # smallest type in any asset, in SVG units
RENDERED_FLOOR = 12.0        # smallest type on screen at the worst column width

# ---------------------------------------------------------------- the graph
# ripple's own shop fixture, github.com/xtelos/ripple at d618a48845bfd4443a7aba8efb10a0bd18137341.
# (callee, caller, where the call is written, under bench/fixtures/shop/)
EDGES = [
    ("tax_for", "price_order", "shop/pricing.py:12  tax.tax_for(net, region)"),
    ("price_order", "place_order", "shop/service.py:22  quote(...), imported as quote at :5"),
    ("price_order", "reprice", "shop/service.py:28  quote(order, [], region)"),
    ("price_order", "test_percent", "tests/test_pricing.py:9  price_order(...)"),
    ("place_order", "test_place", "tests/test_service.py:6  svc.place_order(...)"),
    ("place_order", "test_reprice", "tests/test_service.py:13  svc.place_order(...)"),
    ("reprice", "test_reprice", "tests/test_service.py:14  svc.reprice(...)"),
]
NAMES = {
    "tax_for": "tax_for",                                        # shop/tax.py:6
    "price_order": "price_order",                                # shop/pricing.py:8
    "place_order": "place_order",                                # shop/service.py:17
    "reprice": "reprice",                                        # shop/service.py:26
    "test_percent": "test_percent_discount_and_tax",             # tests/test_pricing.py:6
    "test_place": "test_place_order_applies_best_discount",      # tests/test_service.py:4
    "test_reprice": "test_reprice_drops_discounts",              # tests/test_service.py:11
}
# bench/ground_truth.json:40-42 (query S13): what impact of shop.tax.tax_for must return.
AFFECTED = {"price_order", "place_order", "reprice", "test_percent", "test_place", "test_reprice"}


def hops():
    """Shortest call distance from the changed function, derived from EDGES."""
    dist = {"tax_for": 0}
    frontier = ["tax_for"]
    while frontier:
        found = []
        for callee, caller, _ in EDGES:
            if callee in frontier and caller not in dist:
                dist[caller] = dist[callee] + 1
                found.append(caller)
        frontier = found
    return dist


HOP = hops()


def is_test(key):
    return key.startswith("test_")


# ---------------------------------------------------------------- fonts
FONT_DIR = Path("/usr/share/fonts/truetype/ubuntu")
FONT_PACKAGE = "fonts-ubuntu (built against 0.869+git20240321-0ubuntu2)"
# (file name, SHA-256). Different font bytes would change the glyph outlines or the layout.
SANS_FILE = ("UbuntuSans[wdth,wght].ttf",
             "37e90bba45a2a1172d9f6078e45daebaa1b4e537943205cc1309f142a254fe40")
MONO_FILE = ("UbuntuSansMono[wght].ttf",
             "507870a3fe5737eb5b02f366587d30607c02a5ad45d8fe94b3ee20a80ccad32a")
QUANT = 5  # font units per path unit; 5/1000 em is under 0.15px at 28px


def font_path(name, pinned):
    """The pinned system font, or a loud exit. There is deliberately no fallback."""
    path = FONT_DIR / name
    if not path.is_file():
        sys.exit(f"missing font: {path}\n"
                 f"Install the package {FONT_PACKAGE}. No other font is substituted.")
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != pinned:
        sys.exit(f"font mismatch: {path}\n  pinned sha256 {pinned}\n  found  sha256 {got}\n"
                 f"Install {FONT_PACKAGE}. To adopt a new font build on purpose, update the pin,\n"
                 "regenerate, and look at every asset before committing.")
    return path


class Face:
    def __init__(self, key, source, location):
        self.key = key
        self.font = TTFont(font_path(*source))
        self.set = self.font.getGlyphSet(location=location)
        self.cmap = self.font.getBestCmap()
        self.cache = {}

    def glyph(self, ch):
        if ch not in self.cache:
            name = self.cmap.get(ord(ch))
            if name is None:
                sys.exit(f"font {self.key} has no glyph for {ch!r}")
            g = self.set[name]
            pen = DecomposingRecordingPen(self.set)
            g.draw(pen)
            self.cache[ch] = (compact(pen.value), g.width)
        return self.cache[ch]

    def width(self, s, size):
        return sum(self.glyph(c)[1] for c in s) * size / 1000


def compact(ops):
    """Recording pen ops to a short relative SVG path in QUANT units."""
    out = []
    cur = (0, 0)
    start = (0, 0)
    last = None

    def q(p):
        return (round(p[0] / QUANT), round(p[1] / QUANT))

    def emit(cmd, nums):
        nonlocal last
        text = ""
        for i, n in enumerate(nums):
            s = str(n)
            if i and not s.startswith("-"):
                text += " "
            text += s
        if cmd == last and cmd in "qlhvc":
            out.append(("" if text.startswith("-") else " ") + text)
        else:
            out.append(cmd + text)
        last = cmd

    def line(p):
        nonlocal cur
        dx, dy = p[0] - cur[0], p[1] - cur[1]
        if dx == 0 and dy == 0:
            return
        if dy == 0:
            emit("h", [dx])
        elif dx == 0:
            emit("v", [dy])
        else:
            emit("l", [dx, dy])
        cur = p

    def quad(c, p):
        nonlocal cur
        emit("q", [c[0] - cur[0], c[1] - cur[1], p[0] - cur[0], p[1] - cur[1]])
        cur = p

    for op, args in ops:
        if op == "moveTo":
            p = q(args[0])
            emit("M", [p[0], p[1]])
            cur = start = p
        elif op == "lineTo":
            line(q(args[0]))
        elif op == "qCurveTo":
            pts = list(args)
            if pts[-1] is None:
                sys.exit("on-curve-free contour not supported")
            offs, end = pts[:-1], pts[-1]
            if not offs:
                line(q(end))
                continue
            for i in range(len(offs) - 1):
                mid = ((offs[i][0] + offs[i + 1][0]) / 2, (offs[i][1] + offs[i + 1][1]) / 2)
                quad(q(offs[i]), q(mid))
            quad(q(offs[-1]), q(end))
        elif op == "curveTo":
            a, b, c = (q(p) for p in args)
            emit("c", [a[0] - cur[0], a[1] - cur[1], b[0] - cur[0], b[1] - cur[1],
                       c[0] - cur[0], c[1] - cur[1]])
            cur = c
        elif op in ("closePath", "endPath"):
            out.append("z")
            last = None
            cur = start
    return "".join(out)


R = Face("r", SANS_FILE, {"wght": 440, "wdth": 100})
S = Face("s", SANS_FILE, {"wght": 650, "wdth": 100})
M = Face("m", MONO_FILE, {"wght": 470})


def f(v):
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def luminance(hexcol):
    ch = [int(hexcol[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, name, w, h, title, scale):
        """scale: the smallest factor this asset is ever drawn at on the real page."""
        self.name, self.w, self.h, self.title, self.scale = name, w, h, title, scale
        self.glyphs = {}
        self.defs = []
        self.body = []
        self.css = []
        self.texts = []      # (label, x0, y0, x1, y1)
        self.obstacles = []  # (label, x0, y0, x1, y1)
        self.routes = []     # (label, [(x, y), ...]) lit edges no label may cover
        self.sizes = []
        self.problems = []

    def add(self, s):
        self.body.append(s)

    def _gid(self, face, ch):
        key = (face.key, ch)
        if key not in self.glyphs:
            self.glyphs[key] = (f"{face.key}{ord(ch):x}", face.glyph(ch)[0])
        return self.glyphs[key][0]

    def text(self, x, y, s, face=R, size=FLOOR, fill=SOFT, anchor="start", halo=False):
        width = face.width(s, size)
        if anchor == "middle":
            x -= width / 2
        elif anchor == "end":
            x -= width
        self._check(x, y, s, size, fill, width)
        uses, pen = [], 0.0
        for ch in s:
            d, adv = face.glyph(ch)
            if d:
                uses.append(f'<use href="#{self._gid(face, ch)}" x="{round(pen / QUANT)}"/>')
            pen += adv
        k = size * QUANT / 1000
        run = "".join(uses)
        open_g = f'<g transform="translate({f(x)} {f(y)}) scale({k:.4f} -{k:.4f})"'
        if halo:
            self.add(f'{open_g} fill="{BG}" stroke="{BG}" stroke-width="{f(7 / k)}" '
                     f'stroke-linejoin="round">{run}</g>')
        self.add(f'{open_g} fill="{fill}">{run}</g>')
        return width

    def _check(self, x, y, s, size, fill, width):
        self.sizes.append(size)
        if size < FLOOR:
            self.problems.append(f"type {size}px under floor {FLOOR}: {s!r}")
        if size * self.scale < RENDERED_FLOOR:
            self.problems.append(f"renders at {size * self.scale:.1f}px: {s!r}")
        ratio = contrast(fill, BG_LIFT)
        if ratio < 4.5:
            self.problems.append(f"contrast {ratio:.2f}: {fill} {s!r}")
        self.texts.append((s, x, y - 0.74 * size, x + width, y + 0.22 * size))

    def obstacle(self, label, x0, y0, x1, y1):
        self.obstacles.append((label, x0, y0, x1, y1))

    def lint(self, pad=10):
        def hit(a, b, gap=2.0):
            return a[1] < b[3] + gap and b[1] < a[3] + gap and a[2] < b[4] + gap and b[2] < a[4] + gap

        for t in self.texts:
            if t[1] < pad or t[3] > self.w - pad or t[2] < pad or t[4] > self.h - pad:
                self.problems.append(f"overrun: {t[0]!r} {[round(v) for v in t[1:]]}")
        for i, a in enumerate(self.texts):
            for b in self.texts[i + 1:]:
                if hit(a, b):
                    self.problems.append(f"text overlap: {a[0]!r} / {b[0]!r}")
            for o in self.obstacles:
                if hit(a, o):
                    self.problems.append(f"text on object: {a[0]!r} / {o[0]}")
        for label, pts in self.routes:
            for t in self.texts:
                if any(t[1] - 3 < x < t[3] + 3 and t[2] - 2 < y < t[4] + 2 for x, y in pts):
                    self.problems.append(f"label covers a lit route: {t[0]!r} / {label}")
        return [f"{self.name}: {p}" for p in self.problems]

    def svg(self):
        glyphs = "".join(f'<path id="{i}" d="{d}"/>' for i, d in self.glyphs.values())
        style = ""
        if self.css:
            style = ("<style>" + "".join(self.css) +
                     "@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>")
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{html.escape(self.title)}">'
                f"<title>{html.escape(self.title)}</title>{style}"
                f"<defs>{glyphs}{''.join(self.defs)}</defs>{''.join(self.body)}</svg>\n")


def plate(c, x=0, w=None, h=None):
    """The instrument plate every asset sits on. x and w leave a transparent gutter."""
    w = c.w if w is None else w
    h = c.h if h is None else h
    c.add(f'<rect x="{x}" width="{w}" height="{h}" rx="12" fill="{BG}"/>')


def frame(c, x=0, w=None, h=None):
    w = c.w if w is None else w
    h = c.h if h is None else h
    c.add(f'<rect x="{x + 0.75}" y="0.75" width="{w - 1.5}" height="{h - 1.5}" rx="11.25" fill="none" '
          f'stroke="{EDGE}" stroke-width="1.5"/>')


# ---------------------------------------------------------------- the name
# A monoline geometric face drawn for this page. Each letter is two nested wavefronts: a solid
# core inside a thin rim, separated by a narrow dark channel. Widths are fractions of cap height.
WIDTHS = {"A": .90, "D": .80, "F": .64, "L": .60, "N": .82, "O": 1.0, "R": .76, "Y": .86}
TRACK = .12


def skeleton(ch, w, h, s, inset=0.0):
    """Centre lines for one letter in a w x h box with stroke s. Ends overshoot and get clipped.

    inset pulls the one free interior end (the F arm) back so each wavefront layer closes round it."""
    a, b = s / 2, w - s / 2
    top, bot = s / 2, h - s / 2
    up, dn = -s, h + s
    stem = f"M{f(a)} {f(up)}V{f(dn)}"
    if ch == "L":
        return [stem, f"M{f(a)} {f(bot)}H{f(w + s)}"]
    if ch == "F":
        return [stem, f"M{f(a)} {f(top)}H{f(w + s)}", f"M{f(a)} {f(h * .52)}H{f(w * .9 - inset)}"]
    if ch == "D":
        r = (h - s) / 2
        x = b - r
        return [f"M{f(a)} {f(top)}H{f(x)}A{f(r)} {f(r)} 0 0 1 {f(x)} {f(bot)}H{f(a)}Z"]
    if ch == "R":
        mid = h * .55
        r = (mid - top) / 2
        x = b - r
        x0, x1 = w * .46, w - s * .62
        k = (x1 - x0) / (bot - mid)
        return [stem, f"M{f(a)} {f(top)}H{f(x)}A{f(r)} {f(r)} 0 0 1 {f(x)} {f(mid)}H{f(a)}",
                f"M{f(x0)} {f(mid)}L{f(x1 + k * (dn - bot))} {f(dn)}"]
    if ch == "O":
        r = (h - s) / 2
        return [f"M{f(w / 2 - r)} {f(h / 2)}A{f(r)} {f(r)} 0 1 1 {f(w / 2 + r)} {f(h / 2)}"
                f"A{f(r)} {f(r)} 0 1 1 {f(w / 2 - r)} {f(h / 2)}Z"]
    if ch == "Y":
        jy = h * .53
        x0 = s * .62
        k = (w / 2 - x0) / jy
        return [f"M{f(x0 - k * s)} {f(up)}L{f(w / 2)} {f(jy)}L{f(w - x0 + k * s)} {f(up)}",
                f"M{f(w / 2)} {f(jy)}V{f(dn)}"]
    if ch == "A":
        x0, apex = s * .62, s * .22
        k = (w / 2 - x0) / (h - apex)
        bar = h * .69
        inset = x0 + k * (h - bar)
        return [f"M{f(x0 - k * s)} {f(dn)}L{f(w / 2)} {f(apex)}L{f(w - x0 + k * s)} {f(dn)}",
                f"M{f(inset)} {f(bar)}H{f(w - inset)}"]
    if ch == "N":
        k = (b - a) / h
        return [stem, f"M{f(b)} {f(up)}V{f(dn)}",
                f"M{f(a - k * s)} {f(up)}L{f(b + k * s)} {f(dn)}"]
    sys.exit(f"display face has no {ch!r}")


def word_width(word, h):
    return h * (sum(WIDTHS[ch] for ch in word) + TRACK * (len(word) - 1))


def name_mask(c, rows, h):
    """A mask that is white on the letterforms. rows: (word, x, y_top). Returns boxes."""
    stroke = h * .215
    rim = h * .036       # outer wavefront
    channel = h * .030   # the dark gap
    parts, boxes = [], []
    for word, x, y in rows:
        pen = x
        for ch in word:
            w = h * WIDTHS[ch]
            layers = ""
            for n, (inset, colour) in enumerate(((0, "#fff"), (rim, "#000"), (rim + channel, "#fff"))):
                # Each layer strokes the whole letter as one path, so strokes join instead of stacking.
                sid = f"k{ch}{n if ch == 'F' else ''}"
                if not any(f'id="{sid}"' in d for d in c.defs):
                    c.defs.append(f'<path id="{sid}" d="{"".join(skeleton(ch, w, h, stroke, inset))}"/>')
                cid = f"c{ch}{n}"
                if not any(f'id="{cid}"' in d for d in c.defs):
                    c.defs.append(f'<clipPath id="{cid}"><rect x="{f(inset)}" y="{f(inset)}" '
                                  f'width="{f(w - 2 * inset)}" height="{f(h - 2 * inset)}"/></clipPath>')
                layers += (f'<g clip-path="url(#{cid})"><use href="#{sid}" stroke="{colour}" '
                           f'stroke-width="{f(stroke - 2 * inset)}"/></g>')
            parts.append(f'<g transform="translate({f(pen)} {f(y)})">{layers}</g>')
            pen += w + h * TRACK
        boxes.append((word, x, y, x + word_width(word, h), y + h))
    c.defs.append(f'<mask id="name" maskUnits="userSpaceOnUse" x="0" y="0" width="{c.w}" height="{c.h}">'
                  f'<g fill="none" stroke-linecap="butt" stroke-miterlimit="8">{"".join(parts)}</g></mask>')
    return boxes


# ---------------------------------------------------------------- graph marks
def polar(o, r, deg):
    return (o[0] + r * math.cos(math.radians(deg)), o[1] + r * math.sin(math.radians(deg)))


def arc_points(o, a, b, n=36):
    """A route between two (radius, angle) points that bends along the hop rings."""
    pts = []
    for i in range(n + 1):
        t = i / n
        te = t * t * (3 - 2 * t)
        pts.append(polar(o, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * te))
    return pts


def path_of(pts):
    return "M" + "L".join(f"{f(x)} {f(y)}" for x, y in pts)


def diamond(x, y, r, fill, stroke="none", sw=0):
    return (f'<path d="M{f(x)} {f(y - r)}L{f(x + r)} {f(y)}L{f(x)} {f(y + r)}L{f(x - r)} {f(y)}Z" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')


def caller_mark(x, y):
    return (f'<circle cx="{f(x)}" cy="{f(y)}" r="11" fill="{BG}" stroke="{AMBER}" stroke-opacity=".45" '
            f'stroke-width="1.5"/><circle cx="{f(x)}" cy="{f(y)}" r="6" fill="{AMBER}"/>')


def test_mark(x, y):
    return diamond(x, y, 12.5, BG, MINT, "1.5") + diamond(x, y, 6.5, MINT)


def change_mark(x, y, k=1.0, ticks=(90, 180, 270)):
    """The changed function: a reticle. The same mark, small, labels ripple everywhere."""
    out = (f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(17 * k)}" fill="{BG}" stroke="{AMBER}" stroke-width="1.8"/>'
           f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(8.5 * k)}" fill="{AMBER}"/>')
    if ticks:
        d = "".join("M{} {}L{} {}".format(*map(f, polar((x, y), 21 * k, a) + polar((x, y), 30 * k, a)))
                    for a in ticks)
        out += f'<path d="{d}" stroke="{AMBER}" stroke-width="1.8" fill="none"/>'
    return out


# ---------------------------------------------------------------- motion
# One calm loop. The change fires, the light crosses one hop ring at a time, callers light as it
# reaches them, the tests light last, then the same front carries on through the name and rests.
CYCLE = 10.0
T_FIRE, T_HOP1, T_HOP2, T_TESTS = 4.0, 13.0, 22.0, 33.0   # percent of the loop
T_FADE, T_REST = 56.0, 66.0
PHASE_END = {0: T_FIRE, 1: T_HOP1, 2: T_HOP2, 3: T_TESTS}


def phase(key):
    """When a node lights: callers by hop, every test last, whatever its hop."""
    return 3 if is_test(key) else HOP[key]


def motion_css(radii, reach):
    s1, s2, s3 = (r / reach for r in radii)
    css = [f".fx{{animation-duration:{CYCLE:g}s;animation-iteration-count:infinite;"
           "animation-timing-function:linear}"]
    css.append(f"@keyframes grow{{0%,{T_FIRE}%{{transform:scale(.02)}}{T_HOP1}%{{transform:scale({s1:.3f})}}"
               f"{T_HOP2}%{{transform:scale({s2:.3f})}}{T_TESTS}%{{transform:scale({s3:.3f})}}"
               f"{T_REST - 10}%,100%{{transform:scale(1)}}}}")
    css.append(f"@keyframes ring{{0%,{T_FIRE - .1}%{{opacity:0}}{T_FIRE}%{{opacity:.9}}"
               f"{T_TESTS}%{{opacity:.45}}{T_TESTS + 4}%,100%{{opacity:0}}}}")
    css.append(f"@keyframes light{{0%,{T_HOP2}%{{opacity:0}}{T_TESTS}%,{T_REST - 18}%{{opacity:1}}"
               f"{T_REST - 10}%,100%{{opacity:0}}}}")
    css.append(".front{animation-name:grow,ring}.glowfront{animation-name:grow,light}")
    for p, end in PHASE_END.items():
        # the ping when a node is reached
        css.append(f"@keyframes ping{p}{{0%,{end - .1}%{{opacity:0;transform:scale(.45)}}"
                   f"{end}%{{opacity:1;transform:scale(.55)}}{end + 9}%,100%{{opacity:0;transform:scale(1.35)}}}}"
                   f".ping{p}{{animation-name:ping{p}}}")
        # it then stays lit until the whole blast fades together
        css.append(f"@keyframes lit{p}{{0%,{end - 1}%{{opacity:0}}{end + 1}%,{T_FADE}%{{opacity:1}}"
                   f"{T_REST}%,100%{{opacity:0}}}}.lit{p}{{animation-name:lit{p}}}")
        if p:
            start = PHASE_END[p - 1]
            css.append(f"@keyframes run{p}{{0%,{start - .1}%{{stroke-dashoffset:24;opacity:0}}"
                       f"{start}%{{stroke-dashoffset:24;opacity:1}}{end}%{{stroke-dashoffset:-100;opacity:1}}"
                       f"{end + .1}%,100%{{stroke-dashoffset:-100;opacity:0}}}}.run{p}{{animation-name:run{p}}}")
    return "".join(css)


# ---------------------------------------------------------------- hero
BEZEL_SWEEP = (24, 151)  # degrees, clockwise from the right
HERO_ALT = (
    "Dylan Fodor, Apps Developer at SCS (Software Consulting Services), Easton, PA. A call graph drawn "
    "as rings around one changed function, from ripple's shop example. shop.tax.tax_for changes. "
    "price_order calls it, 1 hop out. place_order, reprice and test_percent_discount_and_tax are 2 hops "
    "out. test_place_order_applies_best_discount and test_reprice_drops_discounts are 3 hops out. "
    "ripple: Know what breaks before you change it.")
TAGLINE_RIPPLE = "Know what breaks before you change it."

# Node positions are angles only: the radius is always the node's hop ring.
# label: (dx, dy, anchor) from the node centre to the text baseline.
WIDE = dict(
    w=FULL, h=618, origin=(660, 232), radii=(94, 188, 282), left=40,
    angle={"price_order": 118, "test_percent": 139, "reprice": 120.5, "place_order": 93,
           "test_reprice": 118, "test_place": 88},
    label={"price_order": (-19, -1, "end"), "reprice": (-19, 6, "end"), "place_order": (19, 17, "start"),
           "test_percent": (-20, 6, "end"), "test_reprice": (-20, 4, "end"), "test_place": (-20, 12, "end")},
    axis=60, name_h=88, name_y=40, row_gap=18)
NARROW = dict(
    w=SLIM, h=820, origin=(300, 368), radii=(96, 192, 288), left=24,
    angle={"price_order": 113, "test_percent": 148, "reprice": 119, "place_order": 94,
           "test_reprice": 121, "test_place": 87},
    label={"price_order": (19, -17, "start"), "reprice": (-19, 7, "end"), "place_order": (6, -29, "start"),
           "test_percent": (None, -42, "start"), "test_reprice": (None, 34, "start"),
           "test_place": (None, 37, "end")},
    # at phone width no test name fits beside its node at 19px, so all three break the same way
    split={"test_percent": ("test_percent_", "discount_and_tax"),
           "test_place": ("test_place_order_", "applies_best_discount"),
           "test_reprice": ("test_reprice_", "drops_discounts")},
    axis=76, name_h=72, name_y=28, row_gap=14)


def hero(narrow):
    g = NARROW if narrow else WIDE
    W, H, O, radii, left = g["w"], g["h"], g["origin"], g["radii"], g["left"]
    c = Canvas(f"hero-{'narrow' if narrow else 'wide'}", W, H, HERO_ALT,
               min(1.0, (NARROW_WORST / SLIM) if narrow else (WIDE_WORST / FULL)))
    r1, r2, r3 = radii
    reach = 560 if narrow else 800
    caption_top = H - (86 if narrow else 66)

    pos = {"tax_for": (0, g["angle"]["price_order"])}
    for key, ang in g["angle"].items():
        pos[key] = (radii[HOP[key] - 1], ang)
    xy = {k: polar(O, *v) for k, v in pos.items()}

    # ---- text is laid out first (so the graticule can break around it) and painted last
    nh, ny = g["name_h"], g["name_y"]
    rows = [("DYLAN", left, ny), ("FODOR", left, ny + nh + g["row_gap"])]
    boxes = name_mask(c, rows, nh)
    name_bottom = rows[1][2] + nh

    mark = len(c.body)
    y = name_bottom + 46
    role = [(y, "Apps Developer @ SCS", S, 28 if narrow else 29, BONE)]
    if narrow:
        role += [(y + 32, "Software Consulting Services", R, 20, SOFT),
                 (y + 58, "Easton, PA", R, 20, SOFT)]
    else:
        role += [(y + 31, "Software Consulting Services  ·  Easton, PA", R, 19, SOFT)]
    for yy, s, face, size, col in role:
        c.text(left, yy, s, face, size, col, halo=True)
    role_boxes = [t[1:] for t in c.texts]

    # the changed function
    if narrow:
        tx, anchor = O[0] - 40, "end"
        c.text(tx, O[1] - 20, "shop.tax", M, 19, SOFT, anchor, halo=True)
        c.text(tx, O[1] + 10, "tax_for", M, 29, BONE, anchor, halo=True)
        c.text(tx, O[1] + 36, "changed", M, 19, AMBER, anchor, halo=True)
        reticle_ticks = (0, 90, 270)
    else:
        tx, anchor = O[0] + 38, "start"
        c.text(tx, O[1] - 24, "shop.tax", M, 19, SOFT, anchor, halo=True)
        c.text(tx, O[1] + 7, "tax_for", M, 31, BONE, anchor, halo=True)
        c.text(tx, O[1] + 32, "changed", M, 19, AMBER, anchor, halo=True)
        reticle_ticks = (90, 180, 270)

    for key, (dx, dy, anchor) in g["label"].items():
        x, yy = xy[key]
        lx = (left if anchor == "start" else W - left) if dx is None else x + dx
        parts = g.get("split", {}).get(key, (NAMES[key],))
        if "".join(parts) != NAMES[key]:
            c.problems.append(f"split name does not rejoin: {key}")
        for n, part in enumerate(parts):
            c.text(lx, yy + dy + 23 * n, part, M, FLOOR, MINT if is_test(key) else BONE, anchor, halo=True)

    # the range scale: one radial axis that names the rings, which is the whole legend
    for i, r in enumerate(radii):
        hx, hy = polar(O, r, g["axis"])
        c.text(hx, hy + 6, f"{i + 1} hop" + ("s" if i else ""), M, FLOOR, MUTED, "middle", halo=True)

    # caption: whose graph this is
    cy = caption_top
    if narrow:
        c.text(left + 48, cy + 36, "ripple", S, 25, BONE)
        c.text(left, cy + 66, TAGLINE_RIPPLE, R, 20, SOFT)
    else:
        wr = c.text(left + 48, cy + 41, "ripple", S, 25, BONE)
        c.text(left + 48 + wr + 22, cy + 41, TAGLINE_RIPPLE, R, 21, SOFT)
    text_layer = c.body[mark:]
    del c.body[mark:]

    # ---- plate
    c.defs.append(f'<clipPath id="plate"><rect width="{W}" height="{H}" rx="12"/></clipPath>')
    c.defs.append(f'<radialGradient id="glow" gradientUnits="userSpaceOnUse" cx="{O[0]}" cy="{O[1]}" '
                  f'r="{r3 * 1.35:.0f}"><stop offset="0" stop-color="{BG_LIFT}"/>'
                  f'<stop offset="1" stop-color="{BG}"/></radialGradient>')
    plate(c)
    c.add(f'<rect width="{W}" height="{H}" rx="12" fill="url(#glow)"/>')
    c.add('<g clip-path="url(#plate)">')

    # ---- the instrument: three hop rings, a bezel and one range axis, all on one centre.
    # It breaks cleanly around the name and role instead of running through them.
    # One stair-shaped break from the left edge, with no gaps between its steps for slivers to show in.
    steps = [(max(b[3] for b in boxes) + 18, name_bottom + 16)]
    steps += [(x1 + 16, y1 + 8) for _, _, x1, y1 in role_boxes]
    for i in range(len(steps) - 2, -1, -1):  # only ever narrows going down: no notches
        steps[i] = (max(steps[i][0], steps[i + 1][0]), steps[i][1])
    holes, top = [], -20
    for right, bottom in steps:
        holes.append((-20, top, right, bottom))
        top = bottom - 12
    knock = "".join(f'<rect x="{f(a)}" y="{f(b)}" width="{f(cx - a)}" height="{f(d - b)}" rx="10"/>'
                    for a, b, cx, d in holes)
    c.defs.append(f'<mask id="clear" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}">'
                  f'<rect width="{W}" height="{caption_top}" fill="#fff"/><g fill="#000">{knock}</g></mask>')
    c.add('<g mask="url(#clear)" fill="none">')
    for r in radii:
        c.add(f'<circle cx="{O[0]}" cy="{O[1]}" r="{r}" stroke="{GRID2}" stroke-width="1.3"/>')
    bezel = r3 + 12
    ticks = ""
    for a in range(*BEZEL_SWEEP, 3):  # only under the graph, so no stubs are left beside the name
        ln = 10 if a % 15 == 0 else 5
        ticks += "M{} {}L{} {}".format(*map(f, polar(O, bezel, a) + polar(O, bezel + ln, a)))
    c.add(f'<path d="{ticks}" stroke="{GRID2}" stroke-width="1.1"/>')
    p0, p1 = polar(O, 34, g["axis"]), polar(O, bezel, g["axis"])
    c.add(f'<path d="M{f(p0[0])} {f(p0[1])}L{f(p1[0])} {f(p1[1])}" stroke="{GRID2}" stroke-width="1.3" '
          f'stroke-dasharray="1.5 5"/>')
    c.add("</g>")

    # ---- the wavefront (motion only, invisible at rest). Centred on the change.
    c.add(f'<g mask="url(#clear)"><g transform="translate({O[0]} {O[1]})">'
          f'<circle class="fx front" r="{reach}" fill="none" stroke="{AMBER}" stroke-width="2" '
          f'vector-effect="non-scaling-stroke" opacity="0"/></g></g>')

    # ---- the name: solid bone at rest; the front lights it as it passes
    c.defs.append(f'<radialGradient id="band"><stop offset=".64" stop-color="{AMBER}" stop-opacity="0"/>'
                  f'<stop offset=".86" stop-color="{AMBER}"/>'
                  f'<stop offset="1" stop-color="{AMBER}" stop-opacity="0"/></radialGradient>')
    c.add(f'<g mask="url(#name)"><rect width="{W}" height="{name_bottom + 2}" fill="{BONE}"/>'
          f'<g transform="translate({O[0]} {O[1]})">'
          f'<circle class="fx glowfront" r="{reach}" fill="url(#band)" opacity="0"/></g></g>')
    for label, x0, y0, x1, y1 in boxes:
        if x1 > W - 20:
            c.problems.append(f"name overruns: {label}")
        c.obstacle(f"name {label}", x0, y0, x1, y1)

    # ---- the real edges, from callee out to caller (the direction a change travels)
    for callee, caller, _ in EDGES:
        pts = arc_points(O, pos[callee], pos[caller])
        d = path_of(pts)
        col = MINT if is_test(caller) else AMBER
        p = phase(caller)
        c.routes.append((f"{callee} to {caller}", [
            (a[0] + (b[0] - a[0]) * i / 5, a[1] + (b[1] - a[1]) * i / 5)
            for a, b in zip(pts, pts[1:]) for i in range(6)]))
        c.add(f'<path d="{d}" stroke="{col}" stroke-opacity=".13" stroke-width="8" fill="none"/>')
        c.add(f'<path d="{d}" stroke="{col}" stroke-opacity=".82" stroke-width="2" fill="none"/>')
        c.add(f'<path class="fx lit{p}" d="{d}" stroke="{col}" stroke-opacity=".3" stroke-width="8" '
              f'fill="none" opacity="0"/>')
        c.add(f'<path class="fx run{p}" d="{d}" pathLength="100" stroke="#fff6e6" stroke-width="3.5" '
              f'fill="none" stroke-linecap="round" stroke-dasharray="20 200" stroke-dashoffset="24" '
              f'opacity="0"/>')

    # ---- nodes
    for key in g["angle"]:
        x, yy = xy[key]
        p = phase(key)
        col = MINT if is_test(key) else AMBER
        c.add(f'<circle class="fx lit{p}" cx="{f(x)}" cy="{f(yy)}" r="21" fill="{col}" fill-opacity=".2" '
              f'opacity="0"/>')
        c.add(test_mark(x, yy) if is_test(key) else caller_mark(x, yy))
        shape = (diamond(0, 0, 27, "none", col, "2") if is_test(key) else
                 f'<circle r="25" fill="none" stroke="{col}" stroke-width="2"/>')
        c.add(f'<g transform="translate({f(x)} {f(yy)})"><g class="fx ping{p}" opacity="0">{shape}</g></g>')
        c.obstacle(f"node {key}", x - 12.5, yy - 12.5, x + 12.5, yy + 12.5)
        for label, x0, y0, x1, y1 in boxes:
            if x0 - 26 < x < x1 + 26 and y0 - 26 < yy < y1 + 26:
                c.problems.append(f"node {key} crowds the name row {label}")

    c.add(f'<circle class="fx lit0" cx="{O[0]}" cy="{O[1]}" r="29" fill="{AMBER}" fill-opacity=".2" opacity="0"/>')
    c.add(change_mark(O[0], O[1], 1.0, reticle_ticks))
    c.add(f'<g transform="translate({O[0]} {O[1]})"><g class="fx ping0" opacity="0">'
          f'<circle r="34" fill="none" stroke="{AMBER}" stroke-width="2.4"/></g></g>')
    c.obstacle("origin", O[0] - 18, O[1] - 18, O[0] + 18, O[1] + 18)

    # ---- caption strip and text
    c.add(f'<rect y="{caption_top}" width="{W}" height="{H - caption_top}" fill="{BG}"/>')
    c.add(f'<path d="M0 {caption_top}H{W}" stroke="{EDGE}" stroke-width="1.5"/>')
    gy = caption_top + (28 if narrow else 33)
    c.add(change_mark(left + 18, gy, .72, ()) +
          f'<circle cx="{left + 18}" cy="{gy}" r="18" fill="none" stroke="{AMBER}" stroke-opacity=".35"/>')
    c.body.extend(text_layer)
    c.add("</g>")
    frame(c)
    c.css.append(motion_css(radii, reach))
    c.geometry = (O, radii, xy)
    return c


# ---------------------------------------------------------------- stack
STACK = [
    ("AI", ["LLM integration (Gemini, OpenAI)", "evals", "MCP"]),
    ("Languages", ["Python", "JavaScript", "TypeScript", "PHP", "SQL"]),
    ("Backend", ["FastAPI", "Node.js"]),
    ("Frontend", ["React", "Next.js"]),
    ("Data", ["PostgreSQL", "MySQL"]),
    ("Infra", ["GitHub Actions", "Docker", "Linux"]),
]
STACK_ALT = "Stack. " + " ".join(f"{k}: {', '.join(v)}." for k, v in STACK)


def values_row(c, x, y, values, face, size, maxx, lead):
    """Values separated by small range-scale dots, wrapping at maxx. Returns the last baseline."""
    gap = size * 1.15
    pen = x
    for v in values:
        width = face.width(v, size)
        if pen > x:
            if pen + gap + width > maxx:
                pen, y = x, y + lead
            else:
                c.add(f'<circle cx="{f(pen + gap / 2)}" cy="{f(y - size * .3)}" r="2.2" fill="{MUTED}"/>')
                pen += gap
        c.text(pen, y, v, face, size, BONE)
        pen += width
    return y


def stack_card(narrow):
    W = SLIM if narrow else FULL
    c = Canvas(f"stack-{'narrow' if narrow else 'wide'}", W, 0, STACK_ALT,
               min(1.0, (NARROW_WORST / SLIM) if narrow else (WIDE_WORST / FULL)))
    left = 24 if narrow else 40
    body_start = len(c.body)
    if narrow:
        y = 40
        for i, (label, values) in enumerate(STACK):
            lead_row = i == 0
            c.text(left, y, label, M, FLOOR, MUTED)
            y = values_row(c, left, y + 30, values, S if lead_row else R, 23 if lead_row else 21,
                           W - left, 29)
            if i < len(STACK) - 1:
                c.add(f'<path d="M{left} {y + 17}H{W - left}" stroke="{EDGE}"/>')
                c.obstacle(f"divider under {label}", left, y + 16.5, W - left, y + 17.5)
                y += 48
        c.h = int(y + 26)
    else:
        value_x, axis_x = 202, 174
        y = 50
        centres = []
        for i, (label, values) in enumerate(STACK):
            lead_row = i == 0
            size = 25 if lead_row else 21
            c.text(left, y, label, M, 21 if lead_row else FLOOR, BONE if lead_row else MUTED)
            if values_row(c, value_x, y, values, S if lead_row else R, size, W - left, 30) != y:
                c.problems.append(f"stack row wraps in the wide art: {label}")
            centres.append(y - 7)
            if lead_row:
                c.add(f'<path d="M{left} {y + 23}H{W - left}" stroke="{EDGE}" stroke-width="1.5"/>')
                c.obstacle("AI divider", left, y + 22, W - left, y + 24)
                y += 60
            else:
                y += 37
        c.h = int(y - 37 + 28)
        # the same range scale as the hero's axis: a ruled spine, one long tick per row
        top, bottom = centres[1] - 14, centres[-1] + 14
        ticks = ""
        k = top
        while k <= bottom + .1:
            ticks += f"M{axis_x} {f(k)}h4"
            k += 37 / 5
        c.add(f'<path d="{ticks}" stroke="{GRID2}" stroke-width="1"/>')
        c.add(f'<path d="M{axis_x} {f(top)}V{f(bottom)}' +
              "".join(f"M{axis_x} {f(v)}h11" for v in centres[1:]) +
              f'" stroke="{GRID2}" stroke-width="1.3" fill="none"/>')
    drawn = c.body[body_start:]
    del c.body[body_start:]
    plate(c)
    c.body.extend(drawn)
    frame(c)
    return c


# ---------------------------------------------------------------- links
LINKS = {
    "ripple": ("ripple on GitHub", "github.com/xtelos/ripple", "https://github.com/xtelos/ripple"),
    "linkedin": ("Dylan on LinkedIn", "linkedin.com/in/dylan-fodor", "https://linkedin.com/in/dylan-fodor"),
}
LINK_ALT = {"ripple": "ripple on GitHub: github.com/xtelos/ripple",
            "linkedin": "Dylan Fodor on LinkedIn: linkedin.com/in/dylan-fodor"}
GUTTER = 9  # transparent inner edge: 9 + 9 + the inline space matches the 23px row gap


def link_card(key, narrow):
    title, shown, _ = LINKS[key]
    accent = AMBER if key == "ripple" else BONE
    if narrow:
        # stacked plates share one paragraph, so the first carries its own space underneath
        W, ph, H = SLIM, 84, (100 if key == "ripple" else 84)
        px, pw = 0, SLIM
        scale = NARROW_WORST / SLIM
        glyph_x, text_x = 24 + 18, 72
    else:
        W, ph, H = PLATE, 88, 88
        px, pw = (0 if key == "ripple" else GUTTER), PLATE - GUTTER
        scale = min(1.0, HALF * WIDE_WORST / PLATE)
        glyph_x, text_x = px + 56, px + 88   # 56 - 18, plus the 2px centring inset, lands on x = 40
    c = Canvas(f"link-{key}-{'narrow' if narrow else 'wide'}", W, H, LINK_ALT[key], scale)
    plate(c, px, pw, ph)
    mid = ph / 2
    if key == "ripple":
        c.add(change_mark(glyph_x, mid, .72, ()) +
              f'<circle cx="{glyph_x}" cy="{f(mid)}" r="18" fill="none" stroke="{AMBER}" stroke-opacity=".35"/>')
    else:
        c.add(f'<circle cx="{glyph_x}" cy="{f(mid)}" r="12.5" fill="none" stroke="{BONE}" stroke-width="1.6"/>'
              f'<circle cx="{glyph_x}" cy="{f(mid)}" r="4" fill="{BONE}"/>')
    base = 37 if narrow else 39
    c.text(text_x, base, title, S, 23, BONE)
    c.text(text_x, base + 27, shown, M, FLOOR, SOFT)
    ax = px + pw - 22
    ay = base - 8
    c.add(f'<path d="M{ax - 24} {ay}H{ax}M{ax - 8} {ay - 7}L{ax} {ay}L{ax - 8} {ay + 7}" fill="none" '
          f'stroke="{accent}" stroke-width="2"/>')
    c.obstacle("arrow", ax - 24, ay - 7, ax, ay + 7)
    frame(c, px, pw, ph)
    return c


# ---------------------------------------------------------------- closing lines
TAGLINE = "Building fast, reliable systems."
ABOUT = "I commit early, commit often, and only occasionally force-push something I'll regret."
CLOSING_ALT = f"{TAGLINE} {ABOUT}"


def wrap(s, face, size, maxw):
    lines, line = [], ""
    for word in s.split(" "):
        trial = (line + " " + word).strip()
        if line and face.width(trial, size) > maxw:
            lines.append(line)
            line = word
        else:
            line = trial
    lines.append(line)
    return lines


def balanced(s, face, size, maxw):
    """The narrowest measure that needs no extra line, so no word is left alone."""
    count = len(wrap(s, face, size, maxw))
    while count > 1 and len(wrap(s, face, size, maxw - 2)) == count:
        maxw -= 2
    return wrap(s, face, size, maxw)


def closing_card(narrow):
    W = SLIM if narrow else FULL
    left = 24 if narrow else 40
    about = balanced(ABOUT, R, 20, W - 2 * left)
    H = (92 + 28 * len(about)) if narrow else 112
    c = Canvas(f"closing-{'narrow' if narrow else 'wide'}", W, H, CLOSING_ALT,
               min(1.0, (NARROW_WORST / SLIM) if narrow else (WIDE_WORST / FULL)))
    plate(c)
    c.text(left, 46, TAGLINE, S, 23 if narrow else 27, BONE)
    for i, line in enumerate(about):
        c.text(left, (84 if narrow else 82) + 28 * i, line, R, 20, SOFT)
    frame(c)
    return c


# ---------------------------------------------------------------- page
README_HEADER = f"""<!-- Generated by: {BUILD}
     The script writes this whole file, so change copy there. Do not hand-edit assets/ or any ?v=
     (a hash of that asset, so a client cannot keep serving a stale copy under an unchanged URL).
     Breakpoint {BREAK}px: GitHub's profile layout changes at {BREAK + 1}px. From there up this column is at
     least {WIDE_WORST}px, so the wide art's smallest type renders at 12px or more. Below it the column
     can drop under 400px. -->

"""


def picture(stem, alt, digests, half=False):
    # Two rules from past bugs. No color-scheme <source>: GitHub's themed-picture resolves the
    # theme half of a combined query and ignores the width half. No width on the <img>: a
    # percentage upscales the narrow art.
    def url(variant):
        name = f"{stem}-{variant}"
        return f"./assets/{name}.svg?v={digests[name]}"

    sources = f'<source media="(max-width: {BREAK}px)" srcset="{url("narrow")}">'
    if half:
        # the width sits on the wide <source>, so the stacked narrow plates keep their own size
        sources += (f'<source media="(min-width: {BREAK + 1}px)" srcset="{url("wide")}" '
                    f'width="{HALF * 100:g}%">')
    # one line on purpose: nothing but the image may sit inside a link
    return f'<picture>{sources}<img src="{url("wide")}" alt="{html.escape(alt)}"></picture>'


def readme_markup(digests):
    def para(*items):
        return '<p align="center">\n' + "".join(f"  {i}\n" for i in items) + "</p>\n"

    links = [f'<a href="{LINKS[k][2]}">{picture("link-" + k, LINK_ALT[k], digests, half=True)}</a>'
             for k in LINKS]
    return "\n".join([para(picture("hero", HERO_ALT, digests)), para(picture("stack", STACK_ALT, digests)),
                      para(*links), para(picture("closing", CLOSING_ALT, digests))])


def lint_graph(c):
    """The drawing must be ripple's graph, on one centre, each node exactly on its hop ring."""
    out = []
    drawn = {caller for _, caller, _ in EDGES}
    if drawn != AFFECTED or set(HOP) != AFFECTED | {"tax_for"}:
        out.append(f"{c.name}: graph is not ripple's ground truth: {sorted(drawn ^ AFFECTED)}")
    O, radii, xy = c.geometry
    for key in AFFECTED:
        got = math.dist(O, xy[key])
        if abs(got - radii[HOP[key] - 1]) > 1e-6:
            out.append(f"{c.name}: {key} is off its ring ({got:.2f})")
    return out


def main():
    canvases = []
    for narrow in (False, True):
        canvases += [hero(narrow), stack_card(narrow), link_card("ripple", narrow),
                     link_card("linkedin", narrow), closing_card(narrow)]
    problems, outputs, digests, total = [], {}, {}, 0
    for c in canvases:
        problems += c.lint()
        if c.name.startswith("hero"):
            problems += lint_graph(c)
        data = c.svg().encode("utf-8")
        outputs[ASSETS / f"{c.name}.svg"] = data
        digests[c.name] = hashlib.sha256(data).hexdigest()[:8]
        total += len(data)
        print(f"{c.name + '.svg':26} {c.w}x{c.h:<5} {len(data):>7} bytes   "
              f"smallest type {min(c.sizes)} -> {min(c.sizes) * c.scale:.1f}px at its worst column")
    outputs[ROOT / "README.md"] = (README_HEADER + readme_markup(digests)).encode("utf-8")
    ASSETS.mkdir(exist_ok=True)
    for path, data in outputs.items():
        if chr(0x2014).encode("utf-8") in data:
            problems.append(f"{path.name}: contains U+2014")
        path.write_bytes(data)
    stray = sorted(p.name for p in ASSETS.glob("*.svg") if p not in outputs)
    if stray:
        problems.append(f"orphaned assets: {stray}")
    print(f"total SVG: {total} bytes ({total / 1024:.1f} KiB)")
    if total >= 250_000:
        problems.append(f"total SVG weight {total} is over 250 KB")
    for p in problems:
        print("LINT", p)
    print(f"lint: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
