"""On-body compositing: put any uploaded garment on the model, server side, with Pillow only.

Runs on save from the admin. Falls back to nothing (the template then shows the flat
shot) rather than writing a broken image.
"""
import os, numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "img", "model", "model.png")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "img", "body")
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


class NotAFlatGarment(Exception):
    pass


def garment_sprite(path):
    im = Image.open(path).convert("RGBA")
    g = np.asarray(im.convert("L")).astype(np.int16)
    alpha = (g < 198).astype(np.uint8) * 255
    cover = float((alpha > 0).mean())
    corners = np.concatenate([g[:40, :40].ravel(), g[:40, -40:].ravel(), g[-40:, :40].ravel(), g[-40:, -40:].ravel()])
    if not (0.06 < cover < 0.90) or corners.mean() < 150:
        raise NotAFlatGarment("not a flat garment on a plain background")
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




def build_body(product_image_path, out_path):
    """Composite one garment image onto the model. Returns True when it wrote a file."""
    try:
        model, mask = load_model()
        quad = torso_quad(mask)
        out = composite(product_image_path, model, mask, quad)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        out.save(out_path)
        return True
    except Exception:
        return False


def body_path_for(image_url):
    base = os.path.basename(image_url or "").rsplit(".", 1)[0]
    if not base:
        return None
    return os.path.join(OUT, f"body-{base}.png")


def rebuild(image_url):
    """Rebuild the on-body image for one uploaded/entered garment image."""
    out = body_path_for(image_url)
    if not out:
        return False
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), image_url.lstrip("/"))
    if not os.path.exists(src):
        return False
    return build_body(src, out)
