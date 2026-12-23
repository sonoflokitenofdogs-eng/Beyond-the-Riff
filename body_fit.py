"""Worn-garment fit: an authored worn-tee template on the model, plus a mesh warp.

The silhouette, neckline and sleeve hems are authored once against the model photo,
so a new product only has to supply fabric colour and print. Pillow + numpy only.
"""
import os, numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(HERE, "static", "img", "model", "model.png")


def model_rgba():
    im = Image.open(MODEL).convert("RGB")
    a = np.asarray(im).astype(np.int16)
    lum = a.mean(axis=2)
    cover = (lum > 45).mean(axis=1)
    rows = np.where(cover > 0.16)[0]
    end = int(rows.max())
    while end > 0 and lum[end].mean() < 30:
        end -= 1
    im = im.crop((0, int(rows.min()), im.width, end + 1))
    a = np.asarray(im).astype(np.int16)
    mx, mn = a.max(axis=2), a.min(axis=2)
    light_bg = (mx > 198) & ((mx - mn) < 16)
    mask = (~light_bg).astype(np.uint8) * 255
    m = Image.fromarray(mask, "L").filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(7))
    m = m.filter(ImageFilter.GaussianBlur(1.4))
    rgba = im.convert("RGBA"); rgba.putalpha(m)
    bbox = m.getbbox()
    return rgba.crop(bbox), m.crop(bbox)


def worn_mask(size):
    """The tee as it sits on this body: shoulders, sleeves to mid-bicep, waist drape."""
    W, H = size
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    sx = W / 1179.0
    def P(x, y):
        return (x * sx, y * sx)
    # torso: shoulder line, sides that follow the ribs, hem that dips at the front
    torso = [P(292, 560), P(420, 520), P(760, 520), P(888, 560),
             P(900, 760), P(868, 980), P(852, 1180), P(838, 1385),
             P(700, 1425), P(500, 1428), P(340, 1385),
             P(322, 1180), P(310, 980), P(280, 760)]
    d.polygon(torso, fill=255)
    # sleeves: over the deltoid, hem cut across the bicep
    d.polygon([P(300, 566), P(224, 634), P(186, 764), P(190, 858), P(258, 872), P(286, 790), P(306, 706)], fill=255)
    d.polygon([P(880, 566), P(956, 634), P(994, 764), P(990, 858), P(922, 872), P(894, 790), P(874, 706)], fill=255)
    # neckline: follows the neck, scooped at the front
    neck = [P(492, 512), P(520, 600), P(590, 640), P(660, 600), P(688, 512), P(660, 508), P(520, 508)]
    d.polygon(neck, fill=0)
    m = m.filter(ImageFilter.GaussianBlur(1.4))
    m = m.point(lambda v: 255 if v > 170 else 0).filter(ImageFilter.GaussianBlur(0.6))
    return m


def light_map(model, mask):
    """Relative light only: his shading without his skin tone, plus form shadow."""
    lum = np.asarray(model.convert("L").filter(ImageFilter.GaussianBlur(11))).astype(np.float32)
    m = np.asarray(mask) > 128
    base = lum[m].mean() if m.any() else 128.0
    rel = (lum - base) / 255.0                       # -1..1 around the local average
    light = 1.0 + np.clip(rel * 1.35, -0.42, 0.34)
    # form shadow: darker toward the sides and under the chest
    h, w = light.shape
    yy, xx = np.mgrid[0:h, 0:w]
    side = np.abs((xx - w * .5) / (w * .5))
    light *= (1.0 - 0.22 * np.clip(side - .45, 0, 1) ** 1.4)
    light *= (1.0 - 0.10 * np.clip((yy - h * .42) / (h * .3), 0, 1))
    arr = np.repeat(light[:, :, None], 3, axis=2)
    return Image.fromarray(np.clip(arr * 255, 0, 255).astype(np.uint8), "RGB")


def mesh_warp(src, size, src_quad, dst_grid, cols=8, rows=10):
    """Piecewise bilinear warp of src into a curved grid (a mesh, not four corners)."""
    W, H = size
    sw, sh = src.size
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    # build destination grid points by interpolating the quad with a chest curve
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = dst_grid
    pts = []
    for j in range(rows + 1):
        v = j / rows
        row = []
        for i in range(cols + 1):
            u = i / cols
            top = (x0 + (x1 - x0) * u, y0 + (y1 - y0) * u)
            bot = (x3 + (x2 - x3) * u, y3 + (y2 - y3) * u)
            x = top[0] + (bot[0] - top[0]) * v
            y = top[1] + (bot[1] - top[1]) * v
            bulge = np.sin(np.pi * u) * np.sin(np.pi * v) * (y1 - y0) * 0.06
            row.append((x, y - bulge))
        pts.append(row)
    for j in range(rows):
        for i in range(cols):
            quad = [pts[j][i], pts[j][i + 1], pts[j + 1][i + 1], pts[j + 1][i]]
            su = [(i / cols) * sw, (j / rows) * sh, ((i + 1) / cols) * sw, ((j + 1) / rows) * sh]
            tile_src = [(su[0], su[1]), (su[2], su[1]), (su[2], su[3]), (su[0], su[3])]
            A, b = [], []
            for (X, Y), (U, V) in zip(quad, tile_src):
                A.append([X, Y, 1, 0, 0, 0, -U * X, -U * Y]); b.append(U)
                A.append([0, 0, 0, X, Y, 1, -V * X, -V * Y]); b.append(V)
            try:
                coef = np.linalg.solve(np.asarray(A, float), np.asarray(b, float))
            except np.linalg.LinAlgError:
                continue
            xs = [p[0] for p in quad]; ys = [p[1] for p in quad]
            bx = (int(min(xs)), int(min(ys)), int(max(xs)) + 1, int(max(ys)) + 1)
            bw, bh = bx[2] - bx[0], bx[3] - bx[1]
            if bw <= 0 or bh <= 0:
                continue
            k = coef[6] * bx[0] + coef[7] * bx[1] + 1.0
            if abs(k) < 1e-9:
                continue
            shifted = [coef[0] / k, coef[1] / k, (coef[0] * bx[0] + coef[1] * bx[1] + coef[2]) / k,
                       coef[3] / k, coef[4] / k, (coef[3] * bx[0] + coef[4] * bx[1] + coef[5]) / k,
                       coef[6] / k, coef[7] / k]
            tile = src.transform((bw, bh), Image.PERSPECTIVE, shifted, Image.BICUBIC)
            out.alpha_composite(tile, (bx[0], bx[1]))
    return out


def worn(product_image, colour_rgb=None):
    model, mmask = model_rgba()
    size = model.size
    mask = worn_mask(size)
    W, H = size
    sx = W / 1179.0
    # fabric: the flat garment's own cloth, warped into the torso
    flat = Image.open(product_image).convert("RGBA")
    g = np.asarray(flat.convert("L")).astype(np.int16)
    sprite_a = (g < 186).astype(np.uint8) * 255
    sprite_a = Image.fromarray(sprite_a, "L").filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(13)).filter(ImageFilter.GaussianBlur(1.2))
    flat.putalpha(sprite_a)
    flat = flat.crop(sprite_a.getbbox())
    bx0, by0, bx1, by1 = mask.getbbox()
    inset = (bx1 - bx0) * 0.03
    torso_quad = [(bx0 + inset, by0), (bx1 - inset, by0),
                  (bx1 - inset * 2, by1), (bx0 + inset * 2, by1)]
    # premultiply before warping, or the transparent paper bleeds a pale fringe
    parr = np.asarray(flat).astype(np.float32)
    parr[..., :3] *= (parr[..., 3:4] / 255.0)
    flat = Image.fromarray(np.clip(parr, 0, 255).astype(np.uint8), "RGBA")
    cloth = mesh_warp(flat, size, None, torso_quad, cols=12, rows=14)
    carr = np.asarray(cloth).astype(np.float32)
    al = carr[..., 3:4] / 255.0
    carr[..., :3] = np.where(al > 0.004, carr[..., :3] / np.maximum(al, 1e-3), 0)
    cloth = Image.fromarray(np.clip(carr, 0, 255).astype(np.uint8), "RGBA")
    cloth.putalpha(ImageChops.multiply(cloth.split()[3], mask))
    lit = ImageChops.multiply(cloth.convert("RGB"), light_map(model, mask)).convert("RGBA")
    lit.putalpha(cloth.split()[3])
    out = model.copy()
    out.alpha_composite(lit)
    return out, mask


if __name__ == "__main__":
    im, mask = worn(os.path.join(HERE, "static", "img", "demo", "p-serpent-tee-black.jpg"))
    im.save("/downloads/fit-test.png")
    print("fit test written", im.size)
