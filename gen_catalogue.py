"""Generate flat-lay garment mockups with original two-ink screen-print artwork."""
import math, random, os
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageOps
import band_art
import numpy as np

OUT = "/workspace/btr/static/img/demo"
S = 1000          # artwork canvas
W, H = 1000, 1250  # product canvas
random.seed(7)
np.random.seed(7)

INK = (18, 16, 13)
PAPER = (237, 230, 216)
RED = (193, 58, 34)


def canvas(size=(S, S)):
    return Image.new("RGBA", size, (0, 0, 0, 0))


def grain(img, amount=8):
    arr = np.asarray(img).astype(np.int16)
    noise = np.random.normal(0, amount, arr.shape[:2])[:, :, None]
    arr[..., :3] = np.clip(arr[..., :3] + noise, 0, 255)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def roughen(img, strength=1):
    """Erode/dilate the alpha a little so edges look printed, not vector."""
    a = img.split()[3]
    a = a.filter(ImageFilter.GaussianBlur(1.1))
    a = a.point(lambda v: 255 if v > 128 + random.randint(-18, 18) * strength else 0)
    out = img.copy()
    out.putalpha(a)
    return out


def d_skull():
    im = canvas(); d = ImageDraw.Draw(im)
    # cranium
    d.ellipse((250, 120, 750, 560), fill=INK)
    # jaw
    d.rounded_rectangle((360, 470, 640, 690), 60, fill=INK)
    # eye sockets
    d.ellipse((330, 280, 460, 400), fill=(0, 0, 0, 0))
    d.ellipse((540, 280, 670, 400), fill=(0, 0, 0, 0))
    # nose
    d.polygon([(500, 400), (470, 480), (530, 480)], fill=(0, 0, 0, 0))
    # teeth
    for i in range(5):
        x = 400 + i * 42
        d.rectangle((x, 560, x + 22, 660), fill=(0, 0, 0, 0))
    # red rays behind
    rays = canvas(); rd = ImageDraw.Draw(rays)
    for a in range(0, 360, 24):
        x = 500 + 470 * math.cos(math.radians(a))
        y = 350 + 470 * math.sin(math.radians(a))
        rd.line((500, 350, x, y), fill=RED, width=10)
    im = Image.alpha_composite(rays, im)
    return roughen(grain(im, 6))


def d_snake():
    im = canvas(); d = ImageDraw.Draw(im)
    pts = []
    for t in range(0, 720, 6):
        r = 300 - t * 0.28
        a = math.radians(t)
        pts.append((500 + r * math.cos(a) * 0.9, 520 + r * math.sin(a)))
    d.line(pts, fill=INK, width=58, joint="curve")
    # head
    hx, hy = pts[-1]
    d.ellipse((hx - 62, hy - 46, hx + 62, hy + 46), fill=INK)
    d.ellipse((hx + 14, hy - 18, hx + 34, hy + 2), fill=RED)
    # fangs
    d.polygon([(hx + 40, hy + 10), (hx + 58, hy + 46), (hx + 34, hy + 40)], fill=RED)
    return roughen(grain(im, 7))


def d_rose():
    im = canvas(); d = ImageDraw.Draw(im)
    # dagger
    d.polygon([(500, 60), (540, 200), (540, 760), (500, 860), (460, 760), (460, 200)], fill=INK)
    d.rectangle((400, 740, 600, 790), fill=INK)
    d.rectangle((470, 790, 530, 1000), fill=INK)
    # rose head in red
    for i, r in enumerate([190, 150, 110, 70]):
        d.ellipse((500 - r, 380 - r, 500 + r, 380 + r), outline=RED, width=26 if i < 2 else 18)
    d.arc((380, 260, 620, 500), 200, 340, fill=RED, width=24)
    return roughen(grain(im, 7))


def d_bolt():
    im = canvas(); d = ImageDraw.Draw(im)
    for i, (dx, sc, col) in enumerate([(-210, 0.8, RED), (0, 1.0, INK), (210, 0.8, RED)]):
        cx = 500 + dx
        pts = [(cx, 120), (cx + 90 * sc, 120), (cx + 20 * sc, 520),
               (cx + 110 * sc, 520), (cx - 60 * sc, 940), (cx - 10 * sc, 600),
               (cx - 100 * sc, 600)]
        d.polygon(pts, fill=col)
    return roughen(grain(im, 6))


def d_moon():
    im = canvas(); d = ImageDraw.Draw(im)
    phases = [(0.12, "full"), (0.5, "half"), (0.85, "cres")]
    for i, cx in enumerate([180, 500, 820]):
        d.ellipse((cx - 150, 350, cx + 150, 650), outline=INK, width=22)
        if i == 0:
            d.ellipse((cx - 150, 350, cx + 150, 650), fill=INK)
        elif i == 1:
            d.pieslice((cx - 150, 350, cx + 150, 650), 90, 270, fill=INK)
        else:
            d.arc((cx - 150, 350, cx + 150, 650), 100, 260, fill=INK, width=60)
    d.line((120, 720, 880, 720), fill=RED, width=16)
    return roughen(grain(im, 6))


def d_eye():
    im = canvas(); d = ImageDraw.Draw(im)
    d.polygon([(500, 240), (880, 500), (500, 760), (120, 500)], fill=INK)
    d.ellipse((360, 380, 640, 620), fill=PAPER)
    d.ellipse((440, 440, 560, 560), fill=RED)
    for a in range(0, 360, 30):
        x = 500 + 460 * math.cos(math.radians(a)); y = 500 + 460 * math.sin(math.radians(a))
        d.line((500 + 400 * math.cos(math.radians(a)), 500 + 400 * math.sin(math.radians(a)), x, y), fill=RED, width=8)
    return roughen(grain(im, 6))


def d_flame():
    im = canvas(); d = ImageDraw.Draw(im)
    pts = [(500, 60), (640, 330), (600, 470), (720, 620), (640, 900),
           (500, 980), (360, 900), (280, 620), (400, 470), (360, 330)]
    d.polygon(pts, fill=INK)
    inner = [(500, 420), (580, 620), (540, 760), (500, 800), (460, 760), (420, 620)]
    d.polygon(inner, fill=RED)
    return roughen(grain(im, 7))


def d_wings():
    im = canvas(); d = ImageDraw.Draw(im)
    d.ellipse((430, 430, 570, 760), fill=INK)  # spine
    for side in (-1, 1):
        for i in range(4):
            y = 420 + i * 110
            x0 = 500 + side * 70
            x1 = 500 + side * (420 - i * 60)
            d.polygon([(x0, y), (x1, y - 40), (x1 - side * 40, y + 130), (x0, y + 60)], fill=INK)
    d.polygon([(470, 400), (530, 400), (500, 300)], fill=RED)
    return roughen(grain(im, 6))


def d_sigil():
    im = canvas(); d = ImageDraw.Draw(im)
    d.ellipse((120, 120, 880, 880), outline=INK, width=26)
    d.ellipse((190, 190, 810, 810), outline=RED, width=10)
    for a in range(0, 360, 45):
        x = 500 + 380 * math.cos(math.radians(a)); y = 500 + 380 * math.sin(math.radians(a))
        d.line((500, 500, x, y), fill=INK, width=18)
    d.ellipse((410, 410, 590, 590), fill=PAPER, outline=INK, width=18)
    d.ellipse((460, 460, 540, 540), fill=RED)
    return roughen(grain(im, 6))


def d_text(word="RIFF", sub="BEYOND THE"):
    im = canvas(); d = ImageDraw.Draw(im)
    try:
        from PIL import ImageFont
        f1 = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 250)
        f2 = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 64)
    except Exception:
        return d_sigil()
    bbox = d.textbbox((0, 0), word, font=f1)
    d.text((500 - (bbox[2] - bbox[0]) / 2, 380), word, font=f1, fill=INK)
    d.text((500 - 190, 700), sub, font=f2, fill=RED)
    d.line((140, 810, 860, 810), fill=INK, width=14)
    d.line((140, 850, 620, 850), fill=RED, width=8)
    return roughen(grain(im, 5))


def d_spider():
    im = canvas(); d = ImageDraw.Draw(im)
    d.ellipse((420, 420, 580, 640), fill=INK)
    d.ellipse((450, 330, 550, 430), fill=INK)
    for side in (-1, 1):
        for i in range(4):
            y = 420 + i * 55
            d.line((500 + side * 60, y, 500 + side * (240 + i * 40), y - 120 + i * 60), fill=INK, width=18)
    d.ellipse((468, 352, 492, 376), fill=RED)
    d.ellipse((508, 352, 532, 376), fill=RED)
    return roughen(grain(im, 6))


def d_chain():
    im = canvas(); d = ImageDraw.Draw(im)
    for i in range(6):
        cx = 160 + i * 140
        d.rounded_rectangle((cx - 70, 420, cx + 70, 640), 70, outline=INK if i % 2 == 0 else RED, width=30)
    d.line((60, 530, 940, 530), fill=INK, width=6)
    return roughen(grain(im, 6))


ART = {
    "skull": d_skull, "snake": d_snake, "rose": d_rose, "bolt": d_bolt,
    "moon": d_moon, "eye": d_eye, "flame": d_flame, "wings": d_wings,
    "sigil": d_sigil, "spider": d_spider, "chain": d_chain,
    "text_riff": lambda: d_text("RIFF", "BEYOND THE"),
    "text_noise": lambda: d_text("NOISE", "WEAR THE"),
}


# ---------------------------------------------------------------- garments
def _user_skull():
    """The user's own skull print, turned into a single-ink screen layer."""
    src = Image.open("/downloads/image-cdec0cdb.jpg").convert("L")
    src = ImageOps.autocontrast(src, cutoff=2)
    a = np.asarray(src).astype(np.float32) / 255.0
    a = np.clip((a - 0.18) * 1.5, 0, 1) ** 0.9
    alpha = Image.fromarray((a * 255).astype(np.uint8), "L")
    ink = Image.new("RGBA", src.size, (18, 16, 13, 255))
    ink.putalpha(alpha)
    bbox = alpha.getbbox()
    ink = ink.crop(bbox)
    w, h = ink.size
    scale = 900 / max(w, h)
    return ink.resize((int(w * scale), int(h * scale)), Image.LANCZOS)


ART["user_skull"] = _user_skull

for _k in band_art.BANDS:
    ART["band_" + _k] = (lambda k=_k: band_art.band(k, seed=abs(hash(k)) % 97))


def shadow(size, shape_mask, blur=30, offset=(0, 34)):
    sh = Image.new("RGBA", size, (0, 0, 0, 0))
    black = Image.new("RGBA", size, (0, 0, 0, 118))
    sh.paste(black, offset, shape_mask)
    return sh.filter(ImageFilter.GaussianBlur(blur))


def tee_mask():
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    d.rounded_rectangle((300, 210, 700, 1080), 26, fill=255)          # body
    d.polygon([(300, 230), (170, 300), (120, 470), (250, 510), (300, 420)], fill=255)  # left sleeve
    d.polygon([(700, 230), (830, 300), (880, 470), (750, 510), (700, 420)], fill=255)  # right sleeve
    d.ellipse((420, 175, 580, 250), fill=255)                          # shoulder curve
    return m.filter(ImageFilter.GaussianBlur(1.2))


def hoodie_mask():
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    d.rounded_rectangle((280, 250, 720, 1120), 34, fill=255)
    d.polygon([(280, 280), (140, 350), (95, 560), (240, 600), (280, 470)], fill=255)
    d.polygon([(720, 280), (860, 350), (905, 560), (760, 600), (720, 470)], fill=255)
    d.ellipse((360, 150, 640, 330), fill=255)   # hood
    return m.filter(ImageFilter.GaussianBlur(1.4))


def tote_mask():
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    d.rounded_rectangle((250, 380, 750, 1120), 8, fill=255)
    d.arc((330, 170, 670, 560), 180, 360, fill=255, width=34)
    return m.filter(ImageFilter.GaussianBlur(1.2))


def cap_mask():
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    d.pieslice((220, 430, 780, 900), 180, 360, fill=255)              # crown
    d.rounded_rectangle((220, 640, 780, 700), 30, fill=255)
    d.pieslice((560, 660, 980, 800), 180, 360, fill=255)              # brim
    return m.filter(ImageFilter.GaussianBlur(1.2))


def fabric(size, colour, seed=1):
    """Flat fabric with a soft light from the top and a little weave."""
    rng = np.random.default_rng(seed)
    base = np.array(colour, dtype=np.float32)
    y = np.linspace(0, 1, size[1])[:, None, None]
    light = 1.12 - 0.22 * y
    arr = np.ones((size[1], size[0], 3), dtype=np.float32) * base
    arr = arr * light
    weave = rng.normal(0, 4.5, (size[1], size[0], 1))
    arr = np.clip(arr + weave, 0, 255)
    img = Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")
    return img


def recolour_ink(art, target):
    arr = np.asarray(art).astype(np.float32)
    r, g, b, a = arr[..., 0], arr[..., 1], arr[..., 2], arr[..., 3]
    dark = (r < 90) & (g < 90) & (b < 90) & (a > 10)
    for i in range(3):
        arr[..., i] = np.where(dark, target[i], arr[..., i])
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def stitch(d, pts, colour, width=3, dash=16):
    for i in range(0, len(pts) - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        length = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(length / dash))
        for k in range(0, steps, 2):
            t0, t1 = k / steps, min(1, (k + 1) / steps)
            d.line((x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0,
                    x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1), fill=colour, width=width)


def render(garment, colour, art_key, art_scale=0.42, art_y=0.36, accent=None, seed=1):
    mask = {"tee": tee_mask, "hoodie": hoodie_mask, "tote": tote_mask, "cap": cap_mask}[garment]()
    bg = Image.new("RGBA", (W, H), PAPER + (255,))
    # paper grain
    bg = grain(bg, 5)

    body = fabric((W, H), colour, seed)
    garment_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    garment_img.paste(body, (0, 0), mask)

    # garment shading: darker at the edges of the mask
    edge = mask.filter(ImageFilter.GaussianBlur(18))
    edge = ImageChops.subtract(mask, edge)
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shade.paste(Image.new("RGBA", (W, H), (0, 0, 0, 60)), (0, 0), edge)
    garment_img = Image.alpha_composite(garment_img, shade)

    # print, sized against the garment body, ink inverted on dark fabric
    body_w = {"tee": 400, "hoodie": 440, "tote": 500, "cap": 300}[garment]
    art_px = int(body_w * art_scale)
    art = ART[art_key]().resize((art_px, art_px), Image.LANCZOS)
    lum = 0.299 * colour[0] + 0.587 * colour[1] + 0.114 * colour[2]
    art = recolour_ink(art, (239, 233, 223) if lum < 105 else (18, 16, 13))
    if accent:
        px = np.asarray(art).astype(np.float32)
        # recolour the ink pass to the shirt's contrast colour if needed
    px_x = int(W / 2 - art.width / 2)
    px_y = int(H * art_y)
    printed = garment_img.copy()
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.paste(art, (px_x, px_y))
    # multiply so the weave shows through the ink
    ink_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ink_layer.paste(art, (px_x, px_y))
    printed = Image.alpha_composite(printed, ink_layer)

    # cloth: folds, hem weight and a darker bottom edge, all inside the silhouette
    folds = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(folds)
    for fx, fw, fa in ((352, 30, 30), (455, 40, 20), (600, 26, 26), (668, 18, 22)):
        fd.rounded_rectangle((fx, 250, fx + fw, 1080), fw // 2, fill=(0, 0, 0, fa))
    folds = folds.filter(ImageFilter.GaussianBlur(24))
    folds.putalpha(ImageChops.multiply(folds.split()[3], mask))
    printed = Image.alpha_composite(printed, folds)

    hem = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(hem).rectangle((0, 1010, W, H), fill=(0, 0, 0, 34))
    hem = hem.filter(ImageFilter.GaussianBlur(26))
    hem.putalpha(ImageChops.multiply(hem.split()[3], mask))
    printed = Image.alpha_composite(printed, hem)

    top = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(top).rectangle((0, 0, W, 300), fill=(255, 255, 255, 26))
    top = top.filter(ImageFilter.GaussianBlur(34))
    top.putalpha(ImageChops.multiply(top.split()[3], mask))
    printed = Image.alpha_composite(printed, top)

    # keep the print inside the garment
    clipped = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    clipped.paste(printed, (0, 0), mask)

    out = Image.alpha_composite(bg, shadow((W, H), mask))
    out = Image.alpha_composite(out, clipped)

    d = ImageDraw.Draw(out)
    # neck opening
    if garment in ("tee", "hoodie"):
        neck = (410, 190, 590, 300) if garment == "tee" else (424, 226, 576, 320)
        d.ellipse(neck, fill=PAPER + (255,))
        d.arc(neck, 0, 360, fill=(0, 0, 0, 55), width=3)
    if garment == "tee":
        # sleeve openings: a darker crescent so the sleeve reads as a tube

        # collar rib: two rings plus rib ticks
        neck = (410, 190, 590, 300)
        # ribbed collar: a real band of cloth around the opening
        d.arc((neck[0] - 6, neck[1] - 6, neck[2] + 6, neck[3] + 6), 190, 350, fill=(0, 0, 0, 55), width=9)
    if garment == "hoodie":
        # kangaroo pocket: a filled panel, not a floating outline
        d.rounded_rectangle((366, 772, 634, 946), 18, fill=(255, 255, 255, 14), outline=(0, 0, 0, 40), width=3)
        # drawstrings
        for x0, x1 in ((470, 458), (530, 542)):
            d.line((x0, 316, x1, 470), fill=(0, 0, 0, 70), width=5)
            d.ellipse((x1 - 6, 470, x1 + 6, 482), fill=(0, 0, 0, 70))
        for cx, cy, rw, rh in ((186, 560, 66, 28), (814, 560, 66, 28)):
            d.arc((cx - rw, cy - rh, cx + rw, cy + rh), 200, 340, fill=(0, 0, 0, 80), width=6)
    if garment == "tote":
        d.line((250, 470, 750, 470), fill=(0, 0, 0, 24), width=3)

    arr = np.asarray(out).astype(np.int16)
    weave = (np.sin(np.arange(H) / 2.4) * 2.6)[:, None, None]
    arr[..., :3] = np.clip(arr[..., :3] + weave, 0, 255)
    noise = np.random.normal(0, 7, arr.shape[:2])[:, :, None]
    arr[..., :3] = np.clip(arr[..., :3] + noise, 0, 255)
    out = Image.fromarray(arr.astype(np.uint8), "RGBA")
    out = out.filter(ImageFilter.GaussianBlur(0.4))
    return out.convert("RGB")


CATALOGUE = [
    ("serpent-tee", "tee", (18, 18, 20), "user_skull", 0.92, 0.26, "Bone Sermon Tee"),
    ("all-seeing-tee", "tee", (30, 32, 36), "band_iron-vesper", 0.92, 0.30, "All Seeing Tee"),
    ("ember-tee", "tee", (122, 44, 32), "band_salt-ash", 0.92, 0.30, "Ember Tee"),
    ("nightwing-tee", "tee", (20, 22, 24), "band_hollow-saints", 0.92, 0.30, "Nightwing Tee"),
    ("chain-tee", "tee", (58, 60, 58), "band_nocturne", 0.92, 0.30, "Chain Tee"),
    ("riff-tee", "tee", (16, 16, 18), "band_riff-worship", 0.92, 0.30, "Riff Tee"),
    ("noise-tee", "tee", (228, 222, 208), "band_bone-choir", 0.92, 0.30, "Noise Tee"),
    ("sigil-tee", "tee", (236, 230, 218), "band_black-meridian", 0.92, 0.30, "Sigil Tee"),
    ("black-moon-tee", "tee", (18, 18, 20), "band_grave-lantern", 0.92, 0.30, "Black Moon Tee"),
    ("after-hours-hoodie", "hoodie", (22, 22, 24), "band_ashen-crown", 0.92, 0.30, "After Hours Hoodie"),
    ("stage-hoodie", "hoodie", (56, 56, 58), "band_wolf-sabbath", 0.92, 0.30, "Stage Hoodie"),
    ("loud-tote", "tote", (30, 28, 26), "band_dead-litany", 0.62, 0.42, "Loud Tote"),
    ("rebel-soul-tee", "tee", (232, 226, 214), "band_hollow-hymns", 0.92, 0.30, "Rebel Soul Tee"),
    ("crimson-ritual-tee", "tee", (122, 44, 32), "band_sepulchre", 0.92, 0.30, "Crimson Ritual Tee"),
    ("midnight-reign-tee", "tee", (22, 22, 24), "band_iron-vesper", 0.92, 0.30, "Midnight Reign Tee"),
    ("iron-discipline-tee", "tee", (58, 60, 58), "band_salt-ash", 0.92, 0.30, "Iron Discipline Tee"),
]

if __name__ == "__main__":
    for i, (slug, garment, colour, art, scale, y, name) in enumerate(CATALOGUE):
        img = render(garment, colour, art, scale, y, seed=i + 3)
        img.save(os.path.join(OUT, f"p-{slug}.jpg"), quality=86, optimize=True, progressive=True)
    # contact sheet
    cols = 4
    rows = (len(CATALOGUE) + cols - 1) // cols
    tw, th = 260, 325
    sheet = Image.new("RGB", (cols * tw, rows * th), "white")
    for i, (slug, *_rest) in enumerate(CATALOGUE):
        im = Image.open(os.path.join(OUT, f"p-{slug}.jpg")).resize((tw, th))
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet.save("/downloads/catalogue.jpg", quality=88)
    print("done", len(CATALOGUE))

# ---------------------------------------------------------------- colourways
COLOURWAYS = {
    "base": None,
    "black": ("Black", "#161618", (22, 22, 24)),
    "bone": ("Bone", "#E7E0D2", (231, 224, 210)),
    "rust": ("Rust", "#7A2C20", (122, 44, 32)),
    "olive": ("Olive", "#4A4C3A", (74, 76, 58)),
    "slate": ("Slate", "#3A3D42", (58, 61, 66)),
}

if __name__ == "__main__" and os.getenv("VARIANTS") == "1":
    for i, (slug, garment, colour, art, scale, y, name) in enumerate(CATALOGUE):
        if garment not in ("tee", "hoodie"):
            continue
        for key in ("black", "bone", "rust"):
            label, hexcode, rgb = COLOURWAYS[key]
            img = render(garment, rgb, art, scale, y, seed=i + 11)
            img.save(os.path.join(OUT, f"p-{slug}-{key}.jpg"), quality=86, optimize=True, progressive=True)
    print("variants done")
