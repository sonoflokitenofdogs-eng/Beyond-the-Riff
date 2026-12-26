"""Generate the blood assets (drip edge tiles + splatters) as SVG.

Run from the repo root: python3 tools/make_blood_assets.py
Writes static/img/blood/*.svg. Deterministic: same output every run.
"""
import math
import os
import random

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "static", "img", "blood")


def edge_points(width, base, seed, wobble=1.1, step=6):
    """A shallow, hand-drawn bottom edge for the solid bar."""
    rnd = random.Random(seed)
    pts = []
    x = 0.0
    y = base
    while x <= width:
        y = base + rnd.uniform(-wobble, wobble)
        pts.append((x, y))
        x += step
    pts.append((width, base))
    return pts


def smooth_path(pts):
    """Catmull-Rom through the points, as cubic beziers."""
    if len(pts) < 2:
        return ""
    d = "M%.2f,%.2f" % pts[0]
    for i in range(len(pts) - 1):
        p0 = pts[max(0, i - 1)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(len(pts) - 1, i + 2)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6.0, p1[1] + (p2[1] - p0[1]) / 6.0)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6.0, p2[1] - (p3[1] - p1[1]) / 6.0)
        d += " C%.2f,%.2f %.2f,%.2f %.2f,%.2f" % (c1[0], c1[1], c2[0], c2[1], p2[0], p2[1])
    return d


def drip(cx, w, length, base, rnd):
    """One hanging drip: a tapered stem with a rounded bead at the tip."""
    wl = (w / 2.0) * rnd.uniform(0.88, 1.12)
    tipx = cx + rnd.uniform(-w * 0.10, w * 0.10)
    tipy = base + length
    r = wl * 0.34
    lean = rnd.uniform(-0.10, 0.10) * w
    d = "M%.2f,%.2f" % (cx - wl, base - 1.5)
    d += " C%.2f,%.2f %.2f,%.2f %.2f,%.2f" % (
        cx - wl * 0.52 + lean, base + length * 0.34,
        tipx - wl * 0.66, base + length * 0.70,
        tipx - r, tipy - r)
    d += " A%.2f,%.2f 0 0 0 %.2f,%.2f" % (r, r, tipx + r, tipy - r)
    d += " C%.2f,%.2f %.2f,%.2f %.2f,%.2f" % (
        tipx + wl * 0.66, base + length * 0.70,
        cx + wl * 0.52 + lean, base + length * 0.34,
        cx + wl, base - 1.5)
    return d + " Z"


def drip_bar(width, height, bar, drips, seed, wobble=1.1):
    """A solid bar at the top with drips hanging off its bottom edge.

    drips: list of (centre_x, stem_width, length)
    """
    rnd = random.Random(seed + 7)
    edge = edge_points(width, bar, seed, wobble)
    d = "M0,0 H%.2f V%.2f " % (width, bar)
    rev = list(reversed(edge))
    d += "L%.2f,%.2f " % rev[0]
    d += smooth_path(rev)[len("M%.2f,%.2f" % rev[0]):]
    d += " L0,0 Z"
    out = ['<path d="%s"/>' % d]
    for cx, w, length in drips:
        out.append('<path d="%s"/>' % drip(cx, w, length, bar, rnd))
        if rnd.random() < 0.5:
            out.append('<ellipse cx="%.2f" cy="%.2f" rx="%.2f" ry="%.2f"/>'
                       % (cx + rnd.uniform(-3.0, 3.0), bar + length + rnd.uniform(5, 12),
                          max(1.0, w * rnd.uniform(0.14, 0.24)),
                          max(1.4, w * rnd.uniform(0.22, 0.34))))
    return out


def write_drip(name, width, height, bar, drips, seed, wobble=1.1):
    body = "\n  ".join(drip_bar(width, height, bar, drips, seed, wobble))
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" '
        'width="%d" height="%d" fill="#000" aria-hidden="true">\n  %s\n</svg>\n'
        % (width, height, width, height, body)
    )
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(svg)
    return path


def splat(size, seed, lobes=24, satellites=30):
    """A thrown splat: a ragged pool, tendrils flung out of it, specks, runs."""
    rnd = random.Random(seed)
    cx = cy = size / 2.0
    R = size * 0.22
    out = []

    # 1. the pool itself: a ragged closed shape
    pts = []
    for i in range(lobes):
        a = (i / lobes) * math.tau + rnd.uniform(-0.05, 0.05)
        r = R * rnd.uniform(0.62, 1.0)
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    d = "M%.2f,%.2f" % pts[0]
    for i in range(len(pts)):
        p1 = pts[i]
        p2 = pts[(i + 1) % len(pts)]
        mid = ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
        vx, vy = mid[0] - cx, mid[1] - cy
        bow = rnd.uniform(-0.20, 0.14)
        d += " Q%.2f,%.2f %.2f,%.2f" % (mid[0] + vx * bow, mid[1] + vy * bow, p2[0], p2[1])
    out.append('<path d="%s Z"/>' % d)

    # 2. tendrils: tapered spikes leaving the pool at speed
    for _ in range(9):
        a = rnd.uniform(0, math.tau)
        r0 = R * rnd.uniform(0.70, 0.95)
        length = R * rnd.uniform(0.35, 1.15)
        half = R * rnd.uniform(0.07, 0.16)
        x0, y0 = cx + math.cos(a) * r0, cy + math.sin(a) * r0
        x1, y1 = cx + math.cos(a) * (r0 + length), cy + math.sin(a) * (r0 + length)
        px, py = -math.sin(a), math.cos(a)
        bend = rnd.uniform(-0.25, 0.25) * half
        d = "M%.2f,%.2f" % (x0 + px * half, y0 + py * half)
        d += " Q%.2f,%.2f %.2f,%.2f" % (
            (x0 + x1) / 2 + px * half * 0.7 + px * bend,
            (y0 + y1) / 2 + py * half * 0.7 + py * bend,
            x1, y1)
        d += " Q%.2f,%.2f %.2f,%.2f" % (
            (x0 + x1) / 2 - px * half * 0.35,
            (y0 + y1) / 2 - py * half * 0.35,
            x0 - px * half, y0 - py * half)
        out.append('<path d="%s Z"/>' % d)
        # the bead the tendril threw off
        if rnd.random() < 0.8:
            out.append('<circle cx="%.2f" cy="%.2f" r="%.2f"/>'
                       % (x1 + rnd.uniform(-6, 6), y1 + rnd.uniform(-6, 6),
                          R * rnd.uniform(0.05, 0.11)))

    # 3. specks, thinning out with distance
    for _ in range(satellites):
        a = rnd.uniform(0, math.tau)
        dist = R * rnd.uniform(1.0, 2.8)
        x, y = cx + math.cos(a) * dist, cy + math.sin(a) * dist
        r = R * (rnd.uniform(0.008, 0.030) if rnd.random() < 0.8 else rnd.uniform(0.035, 0.06))
        out.append('<circle cx="%.2f" cy="%.2f" r="%.2f"/>' % (x, y, r))
    for _ in range(5):
        a = rnd.uniform(0, math.tau)
        dist = R * rnd.uniform(1.0, 2.2)
        x, y = cx + math.cos(a) * dist, cy + math.sin(a) * dist
        rx, ry = R * rnd.uniform(0.05, 0.11), R * rnd.uniform(0.010, 0.022)
        out.append('<ellipse cx="%.2f" cy="%.2f" rx="%.2f" ry="%.2f" transform="rotate(%.1f %.2f %.2f)"/>'
                   % (x, y, rx, ry, math.degrees(a), x, y))

    # 4. two runs sliding down out of the pool
    for _ in range(2):
        x = cx + rnd.uniform(-R * 0.55, R * 0.55)
        y = cy + R * rnd.uniform(0.35, 0.7)
        w = R * rnd.uniform(0.09, 0.16)
        ln = R * rnd.uniform(0.35, 0.85)
        out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f"/>'
                   % (x - w / 2, y, w, ln, w / 2))
        out.append('<circle cx="%.2f" cy="%.2f" r="%.2f"/>' % (x, y + ln, w * 0.62))

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" '
        'width="%d" height="%d" fill="#000" aria-hidden="true">\n  %s\n</svg>\n'
        % (size, size, size, size, "\n  ".join(out))
    )
    path = os.path.join(OUT, "splat-%d.svg" % seed)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(svg)
    return path


def main():
    os.makedirs(OUT, exist_ok=True)
    # header / marquee edge: a thin bar with short, dense drips
    write_drip("drip-line.svg", 260, 30, 3,
               [(14, 6, 7), (34, 9, 16), (58, 5, 5), (83, 11, 20),
                (104, 6, 9), (137, 8, 12), (168, 5, 6), (192, 12, 22),
                (216, 6, 8), (241, 9, 14)],
               seed=11, wobble=0.8)
    # hero / cta / footer edge: a heavier bar with long, slow drips
    write_drip("drip-edge.svg", 340, 84, 7,
               [(20, 13, 30), (46, 8, 14), (78, 17, 58), (104, 7, 12),
                (139, 11, 26), (176, 9, 41), (203, 6, 10), (233, 14, 34),
                (262, 8, 17), (292, 12, 49), (320, 7, 13)],
               seed=23, wobble=1.3)
    # the closing band: fewer, longer runs, so it does not read as a fence
    write_drip("drip-pool.svg", 440, 104, 12,
               [(40, 34, 54), (98, 22, 24), (156, 40, 82), (216, 26, 38),
                (272, 30, 50), (326, 20, 20), (382, 36, 68), (428, 24, 31)],
               seed=41, wobble=2.2)
    splat(800, 3)
    splat(800, 9, lobes=19, satellites=40)
    for name in sorted(os.listdir(OUT)):
        print("wrote", name)


if __name__ == "__main__":
    main()
