#!/usr/bin/env python3
"""Generate the profile page: the banner and avatar in assets/, and the whole of README.md.

Build, from the repo root (takes a minute or two):

    uv run --with numpy==2.5.5 --with pillow==13.0.0 python3 scripts/generate_profile.py

One idea in two crops: a wave in a field of dots. The banner is that field with one ripple in
it; the avatar is the same field with the initials DF pushed up out of it.

Everything is rendered here into still images, so a visitor's machine decodes one picture and
does nothing afterwards. Keep it that way: an animated README image is repainted every frame,
on the CPU for anyone without a graphics card.

assets/avatar.png is uploaded by hand (GitHub > Settings > Public profile); README does not
show it.
"""
import hashlib
import html
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
BUILD = "uv run --with numpy==2.5.5 --with pillow==13.0.0 python3 scripts/generate_profile.py"
SS = 2  # supersampling

W, H = 1692, 700  # banner, twice GitHub's widest README column
THEMES = {  # banner colours: (dot, dot near the ripple)
    "dark": ((132, 146, 170), (255, 132, 71)),
    "light": ((96, 106, 122), (214, 76, 16)),
}
BANNER_LIMIT = 400_000

AVATAR = 1000
AVATAR_LIMIT = 1_000_000  # GitHub refuses a larger upload
NIGHT = np.array([9, 9, 13]) / 255
STEEL = np.array([122, 138, 170]) / 255
ORANGE = np.array([255, 118, 52]) / 255
HOT = np.array([255, 214, 160]) / 255

ALT = "A ripple spreading through a field of dots"
LINKS = (("ripple", "https://github.com/xtelos/ripple"),
         ("LinkedIn", "https://linkedin.com/in/dylan-fodor"))


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * np.clip(t, 0, 1)[:, None]


def project(x, y, z, pitch, cam_y, cam_z, focal):
    """A camera at (0, cam_y, cam_z) looking down by `pitch`: screen offsets and depth."""
    dy, dz = cam_y - y, cam_z - z
    depth = dz * np.cos(pitch) + dy * np.sin(pitch)
    up = -dy * np.cos(pitch) + dz * np.sin(pitch)
    return focal * x / depth, focal * up / depth, depth


def disc(layers, cx, cy, radius, alpha):
    """Composite one anti-aliased dot onto each (premultiplied image, colour in that image) pair."""
    height, width = layers[0][0].shape[:2]
    x0, x1 = max(int(cx - radius - 1), 0), min(int(cx + radius + 2), width)
    y0, y1 = max(int(cy - radius - 1), 0), min(int(cy + radius + 2), height)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    cover = np.clip(radius - np.hypot(xx - cx, yy - cy) + .5, 0, 1) * min(alpha, 1)
    a = cover.astype(np.float32)[..., None]
    for image, color in layers:
        box = image[y0:y1, x0:x1]
        box[:] = box * (1 - a) + color * a


# ------------------------------------------------------------------ banner
def banner(cold, hot):
    gx, gz = np.meshgrid(np.linspace(-9, 9, 181), np.linspace(-3.6, 4.4, 62))
    r = np.hypot(gx - 1.6, gz - .2)
    h = .42 * np.cos(r * 3.3) * np.exp(-r * .24) * (1 - .45 * np.exp(-r * r))
    sx, up, depth = project(gx, h, gz, pitch=.66, cam_y=6.4, cam_z=8.2, focal=1500)
    sx, sy = W / 2 + sx, H * .50 - up
    near = np.clip((14 - depth) / 7, 0, 1)
    crest = np.clip(h / .25, 0, 1)
    radius = 1.5 + 2.6 * near + 2.6 * crest * np.exp(-r * .25)
    heat = np.exp(-(r / 3.1) ** 2)
    edge = smooth(9, 6.2, np.abs(gx)) * smooth(-3.6, -1.8, gz) * smooth(4.4, 3.0, gz)
    opacity = edge * (.25 + .5 * near + .4 * crest + .4 * heat)
    # fade out before the frame, so no dot is cut off by it
    opacity = opacity * smooth(H - 6, H - 80, sy) * smooth(6, 120, sx) * smooth(W - 6, W - 120, sx)

    rgb = np.zeros((H * SS, W * SS, 3), np.float32)
    alpha = np.zeros((H * SS, W * SS, 1), np.float32)
    for i in np.argsort(-depth, axis=None):
        if opacity.flat[i] <= .02:
            continue
        m = heat.flat[i]
        color = (np.array(cold) * (1 - m) + np.array(hot) * m) / 255
        # alpha is the same composite with a colour of one
        disc([(rgb, color), (alpha, 1)], sx.flat[i] * SS, sy.flat[i] * SS,
             radius.flat[i] * SS, opacity.flat[i])

    def down(a):
        return a.reshape(H, SS, W, SS, -1).mean((1, 3))

    rgb, alpha = down(rgb), down(alpha)
    rgb = np.clip(rgb / np.maximum(alpha, 1e-6), 0, 1)
    out = np.concatenate([rgb, np.clip(alpha, 0, 1)], 2)
    return Image.fromarray((out * 255 + .5).astype(np.uint8), "RGBA")


# ------------------------------------------------------------------ avatar
def arc(cx, cz, rx, rz, a0, a1, points=24):
    a = np.radians(np.linspace(a0, a1, points))
    return list(zip(cx + rx * np.cos(a), cz + rz * np.sin(a)))


# DF as centre lines on the field: x runs right, z runs down the picture.
LETTERS = (
    ((-2.75, -2.25), (-2.75, 2.25)),
    ((-2.75, -2.25), *arc(-1.75, 0, 1.45, 2.25, -90, 90), (-2.75, 2.25)),
    ((.95, -2.25), (.95, 2.25)),
    ((.95, -2.25), (2.95, -2.25)),
    ((.95, -.1), (2.45, -.1)),
)
STROKE = .44  # half the width of a letter stroke


def distance(px, pz, lines):
    """Distance from each point to the nearest segment of any line."""
    best = np.full(px.shape, np.inf)
    for line in lines:
        for (ax, az), (bx, bz) in zip(line, line[1:]):
            dx, dz = bx - ax, bz - az
            t = np.clip(((px - ax) * dx + (pz - az) * dz) / (dx * dx + dz * dz), 0, 1)
            best = np.minimum(best, np.hypot(px - ax - t * dx, pz - az - t * dz))
    return best


def avatar():
    size = AVATAR * SS
    y, x = np.mgrid[0:size, 0:size].astype(np.float32) / size
    image = (NIGHT + np.exp(-(np.hypot(x - .5, y - .5) / .30) ** 2)[..., None] * ORANGE * .16).astype(np.float32)
    light = np.zeros_like(image)  # what blooms

    count = 33  # dots along each side of the field
    g = np.linspace(-4, 4, count)
    gx, gz = (a.ravel() for a in np.meshgrid(g, g))
    r = np.hypot(gx, gz)
    on = np.clip((STROKE - distance(gx, gz, LETTERS)) / .16, 0, 1)  # 1 on a letter
    wave = np.cos((r - .3) * 3.1) * np.exp(-r * .12)
    h = on * .8 + (1 - on) * .16 * wave
    color = mix(STEEL * .9, ORANGE, on + (1 - on) * np.exp(-(r / 2) ** 2) * .4)
    color = mix(color, HOT, on * np.exp(-(r / 1.5) ** 2))
    radius = (1 - on) * (.036 + .028 * np.clip(wave, 0, 1)) + on * 4 / (count - 1)
    alpha = (1 - on) * (.24 + .4 * np.clip(wave, 0, 1)) * np.clip((5.0 - r) / 1.4, 0, 1) + on

    pitch, dist, focal = 1.18, 16, 1.70
    sx, up, depth = project(gx, h, gz, pitch, dist * np.sin(pitch), dist * np.cos(pitch), focal)
    sx, sy, radius = (.5 + sx) * size, (.515 - up) * size, radius * focal / depth * size
    for i in np.argsort(-depth):
        if alpha[i] > .02:
            disc([(image, color[i]), (light, color[i] * on[i] * .85)], sx[i], sy[i], radius[i], alpha[i])

    def shrink(a):
        return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize((AVATAR, AVATAR), Image.LANCZOS)

    out = np.asarray(shrink(image), np.float32) / 255
    bloom = shrink(light)
    for blur, strength in ((8, .45), (34, .55)):
        b = np.asarray(bloom.filter(ImageFilter.GaussianBlur(blur)), np.float32) / 255
        out = 1 - (1 - out) * (1 - np.clip(b * strength, 0, 1))
    return Image.fromarray((np.clip(out, 0, 1) * 255 + .5).astype(np.uint8))


# ------------------------------------------------------------------ page
def readme(versions):
    def src(theme):
        return f"./assets/ripple-{theme}.webp?v={versions[theme]}"

    links = "&emsp;&emsp;".join(f'<a href="{url}">{name}</a>' for name, url in LINKS)
    return f"""<!-- Generated by: {BUILD}
     The script writes this whole file, so change it there. Do not hand-edit assets/ or any ?v=
     (a hash of that asset, so a client cannot keep serving a stale copy under an unchanged URL). -->

<p align="center">
  <picture><source media="(prefers-color-scheme: light)" srcset="{src("light")}"><img src="{src("dark")}" alt="{html.escape(ALT)}"></picture>
</p>

<p align="center">
  {links}
</p>
"""


def main():
    ASSETS.mkdir(exist_ok=True)
    written = {}
    for theme, colors in THEMES.items():
        path = ASSETS / f"ripple-{theme}.webp"
        banner(*colors).save(path, quality=90, method=6)
        written[path] = BANNER_LIMIT
    path = ASSETS / "avatar.png"
    avatar().save(path, optimize=True)
    written[path] = AVATAR_LIMIT

    versions = {t: hashlib.sha256((ASSETS / f"ripple-{t}.webp").read_bytes()).hexdigest()[:8] for t in THEMES}
    (ROOT / "README.md").write_text(readme(versions))

    problems = [f"{p.name} is {p.stat().st_size} bytes, limit {limit}"
                for p, limit in written.items() if p.stat().st_size > limit]
    problems += [f"orphaned asset: {p.name}" for p in ASSETS.iterdir() if p not in written]
    for p in written:
        print(f"{p.relative_to(ROOT)}  {p.stat().st_size} bytes")
    if problems:
        sys.exit("\n".join(problems))


if __name__ == "__main__":
    main()
