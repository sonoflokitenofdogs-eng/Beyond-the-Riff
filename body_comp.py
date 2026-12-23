"""Composite the shop's real product onto the customer's model photo."""
import os, numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC = "/downloads/image-8a02634a.png"
OUT = "/workspace/btr/static/img/body"
os.makedirs(OUT, exist_ok=True)


def load_model():
    im = Image.open(SRC).convert("RGB")
    a = np.asarray(im).astype(np.int16)
    lum = a.mean(axis=2)
    cover = (lum > 45).mean(axis=1)
    rows = np.where(cover > 0.16)[0]
    # trim any letterbox that survives at the very bottom
    end = int(rows.max())
    while end > 0 and lum[end].mean() < 30:
        end -= 1
    im = im.crop((0, int(rows.min()), im.width, end + 1))
    a = np.asarray(im).astype(np.int16)
    mx, mn = a.max(axis=2), a.min(axis=2)
    sat = mx - mn
    light_bg = (mx > 198) & (sat < 16)
    mask = (~light_bg).astype(np.uint8) * 255
    m = Image.fromarray(mask, "L").filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(7))
    m = m.filter(ImageFilter.GaussianBlur(1.4))
    rgba = im.convert("RGBA"); rgba.putalpha(m)
    bbox = m.getbbox()
    return rgba.crop(bbox), m.crop(bbox)


def torso_quad(mask):
    """Shoulders and waist read off the figure itself, arms ignored."""
    arr = np.asarray(mask)
    h, w = arr.shape
    sy = int(h * .315)
    hy = int(h * .705)
    def extent(y, lo=.10, hi=.90):
        xs = np.where(arr[y] > 128)[0]
        xs = xs[(xs > w * lo) & (xs < w * hi)]
        return (int(xs.min()), int(xs.max())) if len(xs) else (int(w * .25), int(w * .75))
    lx, rx = extent(sy, .12, .88)
    hl, hr = extent(hy, .18, .82)
    cx = (lx + rx) / 2
    sw = (rx - lx)
    top = sy - int(h * .028)
    return [(cx - sw * .66, top), (cx + sw * .66, top), (cx + sw * .58, hy), (cx - sw * .58, hy)]


def garment_sprite(path):
    im = Image.open(path).convert("RGBA")
    g = np.asarray(im.convert("L")).astype(np.int16)
    alpha = (g < 198).astype(np.uint8) * 255
    alpha = Image.fromarray(alpha, "L").filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(3))
    im.putalpha(alpha)
    return im.crop(alpha.getbbox())


def warp(sprite, quad, size):
    sw, sh = sprite.size
    src = [(0, 0), (sw, 0), (sw, sh), (0, sh)]
    A, b = [], []
    for (x, y), (u, v) in zip(quad, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    coef = np.linalg.solve(np.asarray(A, float), np.asarray(b, float))
    return sprite.transform(size, Image.PERSPECTIVE, coef, Image.BICUBIC)


def composite(product_image, model, mask, quad):
    size = model.size
    g = warp(garment_sprite(product_image), quad, size)
    garr = np.asarray(g).astype(np.float32)
    larr = np.asarray(model.convert("L")).astype(np.float32)
    # fabric takes the light in the photo, so folds and muscle read through the print
    garr[..., :3] = garr[..., :3] * (0.30 + 0.86 * (larr[..., None] / 255.0))
    g = Image.fromarray(np.clip(garr, 0, 255).astype(np.uint8), "RGBA")
    body = model.copy()
    body.alpha_composite(g)
    return body


def build():
    model, mask = load_model()
    quad = torso_quad(mask)
    made = []
    for name in sorted(os.listdir("/workspace/btr/static/img/demo")):
        if not name.startswith("p-") or not name.endswith(".jpg"):
            continue
        out = composite("/workspace/btr/static/img/demo/" + name, model, mask, quad)
        out.save(f"{OUT}/body-{name.replace('.jpg', '.png')}")
        made.append(name)
    return made, model.size, quad


if __name__ == "__main__":
    made, size, quad = build()
    print("composites", len(made), size, quad)
