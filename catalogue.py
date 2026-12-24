"""Single source of truth for the seeded catalogue (name, price, colours, images)."""

def _c(slug, stock=8):
    return [
        {"name": "Black", "hex": "#161618", "image": f"/static/img/demo/p-{slug}-black.jpg", "stock": stock},
        {"name": "Bone",  "hex": "#E7E0D2", "image": f"/static/img/demo/p-{slug}-bone.jpg",  "stock": max(2, stock - 3)},
        {"name": "Rust",  "hex": "#7A2C20", "image": f"/static/img/demo/p-{slug}-rust.jpg",  "stock": max(2, stock - 4)},
    ]


def _photos(slug, stock=8):
    """Real photography: flat-lay per colourway + a worn shot per colourway."""
    return [
        {"name": n, "hex": h, "image": f"/static/img/prod/{slug}-{k}.webp", "stock": s}
        for n, h, k, s in (("Black", "#161618", "black", stock),
                           ("Bone",  "#E7E0D2", "bone",  max(2, stock - 3)),
                           ("Rust",  "#7A2C20", "rust",  max(2, stock - 4)))
    ]


def _p(slug, name, category, price, desc, sizes, image, stock=8, colours=None):
    return {"name": name, "slug": slug, "category": category, "price": price, "description": desc,
            "sizes": sizes, "stock": stock, "image": image, "colours": colours or []}


TEE = "S,M,L,XL,XXL"
HOOD = "S,M,L,XL"

PRODUCTS = [
    _p("serpent-tee", "Bone Sermon Tee", "graphic", 690,
       "Two skulls, bone and sinew, printed for training. Bone-white ink on black, black ink on bone.", TEE,
       "/static/img/prod/serpent-tee-black.webp", 14, _photos("serpent-tee", 10)),
    _p("all-seeing-tee", "Iron Vesper Tee", "dark", 720, "The bell, printed full front. Heavy ink, gym cut.", TEE,
       "/static/img/prod/all-seeing-tee-black.webp", 12, _photos("all-seeing-tee", 9)),
    _p("ember-tee", "Salt & Ash Tee", "graphic", 690, "Salt and ash, printed small on the chest.", TEE,
       "/static/img/prod/ember-tee-rust.webp", 11, _photos("ember-tee", 8)),
    _p("nightwing-tee", "Hollow Saints Tee", "dark", 740, "The serpent and its sigil, arched across the chest.", TEE,
       "/static/img/prod/nightwing-tee-black.webp", 10, _photos("nightwing-tee", 7)),
    _p("chain-tee", "Nocturne IX Tee", "graphic", 660, "A broken chain coiled into a spiral, small on the chest.", TEE,
       "/static/img/prod/chain-tee-black.webp", 12, _photos("chain-tee", 8)),
    _p("riff-tee", "Riff Worship Tee", "dark", 640, "An anvil and a bolt, printed full front.", TEE,
       "/static/img/prod/riff-tee-black.webp", 16, _photos("riff-tee", 11)),
    _p("noise-tee", "Bone Choir Tee", "graphic", 640, "A ribcage with a rose through it, printed full front.", TEE,
       "/static/img/prod/noise-tee-bone.webp", 13, _photos("noise-tee", 9)),
    _p("sigil-tee", "Black Meridian Tee", "graphic", 700, "Compass and dagger, small on the chest.", TEE,
       "/static/img/prod/sigil-tee-bone.webp", 11, _photos("sigil-tee", 8)),
    _p("black-moon-tee", "Grave Lantern Tee", "dark", 720, "A lit lantern, printed full front.", TEE,
       "/static/img/prod/black-moon-tee-black.webp", 10, _photos("black-moon-tee", 7)),
    _p("after-hours-hoodie", "Ashen Crown Hoodie", "extras", 1450, "A thorn crown and a flame on heavy fleece.", HOOD,
       "/static/img/prod/after-hours-hoodie-bone.webp", 8, _photos("after-hours-hoodie", 6)),
    _p("stage-hoodie", "Wolf Sabbath Hoodie", "extras", 1350, "The bat, printed large across the back.", HOOD,
       "/static/img/prod/stage-hoodie-black.webp", 7, _photos("stage-hoodie", 5)),
    _p("loud-tote", "Dead Litany Tote", "extras", 450, "A chained book on heavy canvas.", "ONE",
       "/static/img/prod/loud-tote-single.webp", 20, []),
    _p("rebel-soul-tee", "Hollow Hymns Tee", "graphic", 650, "Crescent and rays, small on the chest.", TEE,
       "/static/img/prod/rebel-soul-tee-black.webp", 18, _photos("rebel-soul-tee", 12)),
    _p("crimson-ritual-tee", "Sepulchre Tee", "graphic", 720, "The skull and the arched name, printed full front.", TEE,
       "/static/img/prod/crimson-ritual-tee-rust.webp", 15, _photos("crimson-ritual-tee", 10)),
    _p("midnight-reign-tee", "Midnight Reign Tee", "dark", 590, "The moth, printed large across the back.", TEE,
       "/static/img/prod/midnight-reign-tee-black.webp", 18, _photos("midnight-reign-tee", 12)),
    _p("iron-discipline-tee", "Iron Discipline Tee", "dark", 680, "A hand on the bar, printed full front.", TEE,
       "/static/img/prod/iron-discipline-tee-rust.webp", 12, _photos("iron-discipline-tee", 9)),
]
