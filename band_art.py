"""Original band-merch artwork: fictional bands, drawn in the genre's visual language."""
import math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

S = 1000
INK = (18, 16, 13)
BONE = (240, 233, 220)
RED = (193, 58, 34)
SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerifCondensed-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf"


def canvas(size=(S, S)):
    return Image.new("RGBA", size, (0, 0, 0, 0))


def font(path, size):
    return ImageFont.truetype(path, size)


def distressed(img, strength=1.0, seed=1):
    """Cracked screen print: punch small holes and thin scratches through the ink."""
    rng = np.random.default_rng(seed)
    a = np.asarray(img.split()[3]).astype(np.float32)
    h, w = a.shape
    n = rng.normal(0, 1, (h, w))
    holes = (n > 1.55 * (1.35 - strength * .35)).astype(np.float32)
    holes = np.asarray(Image.fromarray((holes * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.7))) / 255.0
    for _ in range(int(26 * strength)):
        y = rng.integers(0, h); x = rng.integers(0, w)
        ln = rng.integers(18, 90); th = rng.integers(1, 3)
        a[max(0, y):y + th, x:x + ln] *= 0.15
    a = np.clip(a * (1 - holes * .85), 0, 255)
    out = img.copy(); out.putalpha(Image.fromarray(a.astype(np.uint8)))
    return out


def arc_text(word, size, radius, centre, spread, path=SERIF, tracking=1.0, weight=0):
    """Arched band lettering, letters rotated around the arc."""
    im = canvas()
    d = ImageDraw.Draw(im)
    f = font(path, size)
    widths = [d.textlength(ch, font=f) * tracking for ch in word]
    total = sum(widths)
    theta = math.degrees(total / radius) if radius else spread
    spread = min(theta, spread * 3.2)
    angles = [(-spread / 2 + (spread * (sum(widths[:i]) + widths[i] / 2) / total)) for i in range(len(word))]
    for ch, ang, w in zip(word, angles, widths):
        layer = canvas((int(size * 2.4), int(size * 2.4)))
        ld = ImageDraw.Draw(layer)
        ld.text((layer.width / 2, layer.height / 2), ch, font=f, fill=INK + (255,), anchor="mm")
        if weight:
            for dx in range(-weight, weight + 1):
                for dy in range(-weight, weight + 1):
                    ld.text((layer.width / 2 + dx, layer.height / 2 + dy), ch, font=f, fill=INK + (255,), anchor="mm")
        rot = layer.rotate(-ang, resample=Image.BICUBIC, center=(layer.width / 2, layer.height / 2))
        px = centre[0] + math.sin(math.radians(ang)) * radius - layer.width / 2
        py = centre[1] - math.cos(math.radians(ang)) * radius - layer.height / 2
        im.alpha_composite(rot, (int(px), int(py)))
    return im


def line_text(word, size, y, path=SANS, tracking=1.0, centre=500):
    im = canvas(); d = ImageDraw.Draw(im)
    f = font(path, size)
    tw = sum(d.textlength(c, font=f) * tracking for c in word)
    x = centre - tw / 2
    for c in word:
        d.text((x, y), c, font=f, fill=INK + (255,))
        x += d.textlength(c, font=f) * tracking
    return im


def halftone(w, h, step=7, angle=22, dot=3.2):
    im = canvas((w, h)); d = ImageDraw.Draw(im)
    for y in range(0, h, step):
        for x in range(0, w, step):
            r = dot * (0.35 + 0.65 * (1 - y / h))
            d.ellipse((x, y, x + r, y + r), fill=INK + (255,))
    return im.rotate(angle, resample=Image.BICUBIC, expand=False)


# ---------------------------------------------------------------- motifs
def m_skull():
    im = canvas(); d = ImageDraw.Draw(im)
    d.ellipse((330, 250, 670, 610), fill=INK + (255,))
    d.rounded_rectangle((395, 540, 605, 720), 34, fill=INK + (255,))
    d.ellipse((372, 372, 470, 480), fill=(0, 0, 0, 0))
    d.ellipse((530, 372, 628, 480), fill=(0, 0, 0, 0))
    d.polygon([(500, 470), (470, 545), (530, 545)], fill=(0, 0, 0, 0))
    for i in range(5):
        d.rectangle((420 + i * 36, 590, 436 + i * 36, 706), fill=(0, 0, 0, 0))
    return im


def m_eagle():
    im = canvas(); d = ImageDraw.Draw(im)
    d.polygon([(500, 300), (560, 470), (500, 620), (440, 470)], fill=INK + (255,))
    for s in (-1, 1):
        pts = [(500, 360), (500 + s * 150, 330), (500 + s * 320, 390), (500 + s * 430, 470),
               (500 + s * 300, 470), (500 + s * 250, 520), (500 + s * 200, 500), (500 + s * 120, 540)]
        d.polygon([(500, 420)] + pts, fill=INK + (255,))
    d.polygon([(470, 290), (530, 290), (500, 240)], fill=INK + (255,))
    return im


def m_serpent():
    im = canvas(); d = ImageDraw.Draw(im)
    for seg, (t0, t1, wdt) in enumerate(((0, 2.1, 54), (2.1, 4.2, 40), (4.2, 6.3, 28))):
        pts = [(500 + (44 + 27 * t) * math.cos(t) * .84, 470 + (44 + 27 * t) * math.sin(t) * .84)
               for t in np.linspace(t0, t1, 90)]
        d.line(pts, fill=INK + (255,), width=wdt, joint="curve")
        for px, py in pts[-6:]:
            d.ellipse((px - wdt / 2, py - wdt / 2, px + wdt / 2, py + wdt / 2), fill=INK + (255,))
    # head
    d.polygon([(470, 300), (530, 300), (540, 350), (500, 392), (460, 350)], fill=INK + (255,))
    d.polygon([(500, 250), (486, 300), (514, 300)], fill=INK + (255,))
    d.ellipse((486, 318, 500, 332), fill=RED + (255,))
    d.ellipse((502, 318, 516, 332), fill=RED + (255,))
    return im


def m_moon():
    im = canvas(); d = ImageDraw.Draw(im)
    d.ellipse((330, 280, 670, 620), fill=INK + (255,))
    d.ellipse((400, 250, 720, 570), fill=(0, 0, 0, 0))
    for i in range(14):
        a = math.radians(i * (360 / 14))
        d.line((500 + 200 * math.cos(a), 450 + 200 * math.sin(a), 500 + 260 * math.cos(a), 450 + 260 * math.sin(a)),
               fill=INK + (255,), width=7)
    return im


def m_flame():
    im = canvas(); d = ImageDraw.Draw(im)
    d.polygon([(500, 240), (610, 430), (560, 470), (620, 560), (540, 700), (460, 700), (380, 560),
               (440, 470), (390, 430)], fill=INK + (255,))
    d.polygon([(500, 430), (545, 530), (500, 620), (455, 530)], fill=(0, 0, 0, 0))
    return im


MOTIFS = {"skull": m_skull, "eagle": m_eagle, "serpent": m_serpent, "moon": m_moon, "flame": m_flame}


def band_art(name, motif, drop, seed=1, arch=True, dates=()):
    im = canvas()
    halo = halftone(1000, 1000, step=9, dot=2.4)
    mask = Image.new("L", (1000, 1000), 0)
    ImageDraw.Draw(mask).ellipse((120, 120, 880, 880), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(40))
    halo.putalpha(ImageChops.multiply(halo.split()[3], mask))
    im.alpha_composite(halo)
    mot = MOTIFS[motif]()
    bbox = mot.split()[3].getbbox()
    if bbox:
        mot = mot.crop(bbox)
    w, h = mot.size
    scale = 430 / max(w, h)
    mot = mot.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    mx = int((1000 - mot.width) / 2)
    im.alpha_composite(mot, (mx, 330))
    if arch:
        im.alpha_composite(arc_text(name, 84, 330, (500, 500), 150, weight=1))
    else:
        im.alpha_composite(line_text(name, 96, 130))
    im.alpha_composite(line_text(drop, 34, 830, tracking=1.22))
    for i, dline in enumerate(dates[:3]):
        im.alpha_composite(line_text(dline, 21, 872 + i * 26, tracking=1.15))
    im = distressed(im, 1.0, seed)
    return im


# ---------------------------------------------------------------- the label's roster
BANDS = {
    "sepulchre": dict(name="SEPULCHRE", motif="skull", drop="EUROPEAN TOUR 2026",
                      dates=("CAIRO 14.03", "BERLIN 22.03", "PARIS 29.03")),
    "iron-vesper": dict(name="IRON VESPER", motif="eagle", drop="THE HAMMER FALLS",
                        dates=("ATHENS 02.04", "ROME 09.04")),
    "salt-ash": dict(name="SALT & ASH", motif="flame", drop="VOL. I — NO GOSPEL", dates=()),
    "hollow-saints": dict(name="THE HOLLOW SAINTS", motif="serpent", drop="LENT 2026",
                          dates=("GIZA 18.05", "ALEX 21.05")),
    "nocturne": dict(name="NOCTURNE IX", motif="moon", drop="NINE NIGHTS", dates=("CAIRO 01.06",)),
    "riff-worship": dict(name="RIFF WORSHIP", motif="flame", drop="STONER MASS", dates=()),
    "bone-choir": dict(name="BONE CHOIR", motif="skull", drop="HYMNS FOR THE DEAF", dates=()),
    "black-meridian": dict(name="BLACK MERIDIAN", motif="moon", drop="SOUTH OF HEAVEN", dates=()),
    "grave-lantern": dict(name="GRAVE LANTERN", motif="flame", drop="SIX LIT CANDLES",
                          dates=("CAIRO 07.07", "TUNIS 12.07")),
    "ashen-crown": dict(name="ASHEN CROWN", motif="skull", drop="NO KING BUT RUST", dates=()),
    "wolf-sabbath": dict(name="WOLF SABBATH", motif="eagle", drop="TEETH OF THE NORTH",
                         dates=("OSLO 03.08", "CAIRO 19.08")),
    "dead-litany": dict(name="DEAD LITANY", motif="serpent", drop="PRAYERS IN REVERSE", dates=()),
    "hollow-hymns": dict(name="HOLLOW HYMNS", motif="moon", drop="THE LONG DARK", dates=()),
}


def band(key, seed=1):
    b = BANDS[key]
    return band_art(b["name"], b["motif"], b["drop"], seed=seed, dates=b.get("dates", ()))
