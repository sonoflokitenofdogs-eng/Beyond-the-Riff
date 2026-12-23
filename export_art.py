import os, numpy as np
from PIL import Image
import gen_catalogue as G
OUT="/workspace/btr/static/img/art"; os.makedirs(OUT, exist_ok=True)
for slug, garment, colour, art, scale, y, name in G.CATALOGUE:
    a = G.ART[art]().resize((560,560), Image.LANCZOS)
    arr = np.asarray(a).astype(np.int16)
    rgb, al = arr[...,:3], arr[...,3]
    lum = rgb.mean(axis=2)
    reddish = (rgb[...,0] - rgb[...,1] > 30) & (rgb[...,0] - rgb[...,2] > 30)
    for tone, col in (("dark",(20,18,16)),("light",(240,233,220))):
        out = arr.copy()
        m = (~reddish) & (al > 20)
        out[...,0][m], out[...,1][m], out[...,2][m] = col
        Image.fromarray(out.astype(np.uint8), "RGBA").save(f"{OUT}/{slug}-{tone}.png")
print("art exported", len(os.listdir(OUT)))
