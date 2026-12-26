import hashlib
import os
import re
import secrets
from datetime import datetime, timedelta
from decimal import Decimal
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, flash, session, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy import text
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from i18n import translate

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address, default_limits=[])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def t(key, **kwargs):
    """Translate a chrome string for the language in the current session."""
    return translate(key, session.get("lang", "en"), **kwargs)


def normalize_phone(value):
    """Reduce an Egyptian number to its 10 significant digits for matching."""
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("0020"):
        digits = digits[4:]
    elif digits.startswith("20"):
        digits = digits[2:]
    if digits.startswith("0"):
        digits = digits[1:]
    return digits[-10:]


PRODUCT_IMAGE_SIZE = (1120, 1400)   # 4:5, the ratio every catalogue photograph uses


def normalise_product_image(raw):
    """Crop to the catalogue ratio and resize. Falls back to the original bytes."""
    try:
        from PIL import Image, ImageOps
        import io
        im = Image.open(io.BytesIO(raw))
        im = ImageOps.exif_transpose(im).convert("RGB")
        target_w, target_h = PRODUCT_IMAGE_SIZE
        src_ratio = im.width / im.height
        want = target_w / target_h
        if src_ratio > want:
            new_w = int(im.height * want)
            left = (im.width - new_w) // 2
            im = im.crop((left, 0, left + new_w, im.height))
        elif src_ratio < want:
            new_h = int(im.width / want)
            top = (im.height - new_h) // 2
            im = im.crop((0, top, im.width, top + new_h))
        im = im.resize((target_w, target_h), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, "JPEG", quality=88, optimize=True, progressive=True)
        return out.getvalue(), "image/jpeg"
    except Exception:
        return raw, None


# the colours the shop knows, so the owner picks instead of typing a name
KNOWN_COLOURS = [
    ("Black", "#161618"), ("Bone", "#E7E0D2"), ("Rust", "#7A2C20"),
    ("White", "#F4F1EA"), ("Cream", "#EDE6D8"), ("Grey", "#6E655A"),
    ("Navy", "#1B2436"), ("Olive", "#4A4E36"), ("Charcoal", "#2B2C2E"),
    ("Ash", "#B9B4AA"), ("Stone", "#CFC6B4"), ("Sand", "#D8C7A8"),
    ("Khaki", "#8A7B5C"), ("Brown", "#5A4032"), ("Chocolate", "#3E2C22"),
    ("Burgundy", "#5C1F24"), ("Wine", "#6E2230"), ("Maroon", "#4E1A1E"),
    ("Red", "#B23127"), ("Orange", "#C4632A"), ("Mustard", "#C39B3A"),
    ("Yellow", "#E0C24A"), ("Lime", "#B7C93A"), ("Forest", "#2E4436"),
    ("Green", "#3C6B4A"), ("Teal", "#2C5A5A"), ("Sky", "#7FA8C4"),
    ("Blue", "#2F4C7A"), ("Indigo", "#2B2F55"), ("Purple", "#4A3560"),
    ("Plum", "#5A2E4A"), ("Pink", "#D79BA6"), ("Blush", "#E3C2BE"),
    ("Mint", "#A8C7B4"), ("Ivory", "#F2EDE0"), ("Ecru", "#E4D9C3"),
]

WORN_EDGE_BLUR = 1.8


def _image_bytes(image, fmt="WEBP", **kwargs):
    import io
    out = io.BytesIO()
    image.save(out, fmt, **kwargs)
    return out.getvalue()


def _on_transparent_canvas(rgba):
    """Fit a cut-out onto the catalogue canvas: same size, same footing."""
    from PIL import Image
    alpha = rgba.getchannel("A").point(lambda v: 255 if v > 12 else 0)
    box = alpha.getbbox()
    if not box:
        raise ValueError("That worn photo is empty once the background is removed.")
    subject = rgba.crop(box)
    width, height = PRODUCT_IMAGE_SIZE
    margin = 0.045
    scale = min(width * (1 - 2 * margin) / subject.width,
                height * (1 - 2 * margin) / subject.height)
    subject = subject.resize((max(1, int(subject.width * scale)),
                              max(1, int(subject.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    x = (width - subject.width) // 2
    y = int(height - subject.height - height * margin * 0.7)
    canvas.alpha_composite(subject, (max(0, x), max(0, y)))
    return canvas


def _solve(matrix, vector):
    """Small Gaussian elimination, so the image path needs nothing but Pillow."""
    n = len(vector)
    rows = [list(matrix[i]) + [vector[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < 1e-9:
            raise ValueError("singular")
        rows[col], rows[pivot] = rows[pivot], rows[col]
        lead = rows[col][col]
        for r in range(col + 1, n):
            factor = rows[r][col] / lead
            if factor:
                for c in range(col, n + 1):
                    rows[r][c] -= factor * rows[col][c]
    out = [0.0] * n
    for r in range(n - 1, -1, -1):
        total = rows[r][n] - sum(rows[r][c] * out[c] for c in range(r + 1, n))
        out[r] = total / rows[r][r]
    return out


def _fit_backdrop(samples, width, height, keep_only=None):
    """Fit colour as a smooth quadratic of position: a plain wall is never flat."""
    terms = 6
    ata = [[0.0] * terms for _ in range(terms)]
    atb = [[0.0] * terms for _ in range(3)]
    used = 0
    for x, y, colour in samples:
        if keep_only is not None and max(abs(colour[i] - keep_only[i]) for i in range(3)) > 34:
            continue
        u = x / width - 0.5
        v = y / height - 0.5
        basis = (1.0, u, v, u * u, u * v, v * v)
        for i in range(terms):
            for j in range(terms):
                ata[i][j] += basis[i] * basis[j]
            for ch in range(3):
                atb[ch][i] += basis[i] * colour[ch]
        used += 1
    if used < terms * 4:
        raise ValueError("That worn photo's background is not one even colour, so it cannot "
                         "be cut out. Shoot the garment against a plain wall or a sheet, or "
                         "upload a PNG/WEBP that already has a transparent background.")
    return [_solve(ata, atb[ch]) for ch in range(3)]


def matte_worn_image(raw):
    """Turn an uploaded worn photograph into a cut-out with its own feathered edge.

    The page must never show a framed rectangle behind a model, so the backdrop
    is modelled from the frame edge, removed, and the edge is feathered in the
    alpha channel itself. An upload that already carries transparency is used as
    it is. Anything we cannot separate cleanly is refused with a plain sentence
    rather than pasted in as a rectangle.
    """
    from PIL import Image, ImageFilter, ImageOps
    import io

    try:
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
    except Exception:
        raise ValueError("That file is not an image we can read.")

    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        if rgba.getchannel("A").getextrema()[0] < 240:
            return _image_bytes(_on_transparent_canvas(rgba), "WEBP", quality=92, method=6)

    rgb = image.convert("RGB")
    if min(rgb.size) < 200:
        raise ValueError("That photo is too small to use. Send one at least 1200px on its long side.")
    rgb.thumbnail((1400, 1750), Image.LANCZOS)

    # work small: the mask is feathered anyway, and this keeps an upload quick
    work = rgb.copy()
    work.thumbnail((420, 525), Image.LANCZOS)
    width, height = work.size
    pixels = work.load()

    band = max(2, min(width, height) // 40)
    samples = []
    for x in range(0, width, 2):
        for y in list(range(band)) + list(range(height - band, height)):
            samples.append((x, y, pixels[x, y]))
    for y in range(0, height, 2):
        for x in list(range(band)) + list(range(width - band, width)):
            samples.append((x, y, pixels[x, y]))
    corners = [pixels[0, 0], pixels[width - 1, 0], pixels[0, height - 1], pixels[width - 1, height - 1]]
    mean_corner = tuple(sum(c[i] for c in corners) / 4.0 for i in range(3))
    if max(max(abs(c[i] - mean_corner[i]) for i in range(3)) for c in corners) > 64:
        raise ValueError("That worn photo's background is not one even colour, so it cannot "
                         "be cut out. Shoot the garment against a plain wall or a sheet, or "
                         "upload a PNG/WEBP that already has a transparent background.")
    coeffs = _fit_backdrop(samples, width, height, keep_only=mean_corner)

    mask = Image.new("L", (width, height), 0)
    out = mask.load()
    for y in range(height):
        v = y / height - 0.5
        for x in range(width):
            u = x / width - 0.5
            basis = (1.0, u, v, u * u, u * v, v * v)
            r, g, b = pixels[x, y]
            worst = 0.0
            for ch, value in ((0, r), (1, g), (2, b)):
                c = coeffs[ch]
                predicted = (c[0] * basis[0] + c[1] * basis[1] + c[2] * basis[2]
                             + c[3] * basis[3] + c[4] * basis[4] + c[5] * basis[5])
                delta = abs(value - predicted)
                if delta > worst:
                    worst = delta
            if worst > 30:
                out[x, y] = 255

    # keep the subject solid: close pinholes, then feather the outer edge
    mask = mask.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
    subject_fraction = mask.histogram()[255] / float(width * height)
    if subject_fraction < 0.03:
        raise ValueError("We could not find a clean edge around the garment in that worn photo. "
                         "Shoot it against a plain wall or a sheet, or upload a PNG/WEBP that "
                         "already has a transparent background.")
    if subject_fraction > 0.90:
        raise ValueError("The garment and the background are too close in colour to separate "
                         "(cream on cream). Use a backdrop that contrasts with the garment, or "
                         "upload a PNG/WEBP that already has a transparent background.")

    alpha = mask.resize(rgb.size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(WORN_EDGE_BLUR))
    cut = rgb.convert("RGBA")
    cut.putalpha(alpha)
    return _image_bytes(_on_transparent_canvas(cut), "WEBP", quality=92, method=6)


def store_worn_image(file_storage):
    """Save a worn photograph as a matted cut-out. Raises ValueError with a reason."""
    raw = file_storage.read()
    if not raw:
        return ""
    data = matte_worn_image(raw)
    image = ProductImage(filename=(file_storage.filename or "worn")[:160], mime="image/webp", data=data)
    db.session.add(image)
    db.session.flush()
    return f"/media/{image.id}"


def store_product_image(file_storage):
    """Save an uploaded photograph into the database and return its URL."""
    raw = file_storage.read()
    if not raw:
        return ""
    data, mime = normalise_product_image(raw)
    image = ProductImage(filename=(file_storage.filename or "upload")[:160],
                         mime=mime or (file_storage.mimetype or "application/octet-stream"),
                         data=data)
    db.session.add(image)
    db.session.flush()
    return f"/media/{image.id}"


def asset_version():
    """A token that changes whenever the stylesheet or the script changes.

    Static files are served with a four-hour cache, so a page opened before a
    deploy would keep the old CSS without this: the URL has to change with it.
    """
    stamp = []
    for name in ("css/style.css", "css/blood.css", "js/site.js", "audio/sonne.mp3"):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", name)
        try:
            stat = os.stat(path)
            stamp.append(f"{int(stat.st_mtime)}-{stat.st_size}")
        except OSError:
            stamp.append(name)
    return hashlib.sha256("|".join(stamp).encode("utf-8")).hexdigest()[:8]


def stable_secret_key():
    """A SECRET_KEY that is identical in every worker and container.

    A random per-process key breaks CSRF tokens and sessions as soon as the host
    runs more than one worker: the form is signed by one process and verified by
    another. Read it from the environment when it is set, otherwise derive it
    deterministically from values the host already provides.
    """
    explicit = os.getenv("SECRET_KEY")
    if explicit:
        return explicit
    material = "|".join([
        os.getenv("ADMIN_PASSWORD", ""),
        os.getenv("DATABASE_URL", "sqlite"),
        os.getenv("SHOP_EMAIL", "hello@beyondtheriff.com"),
        "beyond-the-riff/session-key/v1",
    ])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def database_uri():
    uri = os.getenv("DATABASE_URL", "sqlite:///beyond_the_riff.db")
    if uri.startswith("postgres://"):
        uri = uri.replace("postgres://", "postgresql://", 1)
    return uri


class ProductImage(db.Model):
    """Uploaded product photograph, stored in the database.

    The host runs several containers, so a file written to one container's disk
    is invisible to the others and disappears on redeploy. The bytes live here
    and are served from /media/<id>.
    """
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(160), default="")
    mime = db.Column(db.String(40), default="image/jpeg")
    data = db.Column(db.LargeBinary, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Setting(db.Model):
    """Tiny key/value store for one-off boot actions that must run exactly once."""
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.String(255), default="")


# The owner account is created from ADMIN_PASSWORD the first time the shop boots
# on an empty database. After that it is never touched: whatever the owner sets
# in /admin/account survives every redeploy, and the environment is not a
# password store. No password lives in this repository, which is public.
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Customer(UserMixin, db.Model):
    """Storefront customer. Separate from the admin User table on purpose."""

    __tablename__ = "customer"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(40), nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def get_id(self):
        return "c%d" % self.id

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    slug = db.Column(db.String(180), unique=True, nullable=False)
    description = db.Column(db.Text, default="")
    category = db.Column(db.String(40), default="graphic")
    price = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    image_url = db.Column(db.String(1000), default="")
    sizes = db.Column(db.String(100), default="S,M,L,XL")
    stock = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
    # "catalogue" = seeded from catalogue.py, "owner" = created in the admin.
    # Only catalogue rows are retired when a slug leaves catalogue.py.
    source = db.Column(db.String(20), default="owner")
    # which garment the fit copy should describe, and an optional override
    garment = db.Column(db.String(20), default="tee")
    fit_note = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    colours = db.relationship("ProductColour", backref="product", cascade="all, delete-orphan",
                              order_by="ProductColour.position", lazy=True)

    def colour_for(self, name):
        name = (name or "").strip().lower()
        for colour in self.colours:
            if colour.name.lower() == name:
                return colour
        return None


class ProductColour(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    name = db.Column(db.String(40), nullable=False)
    hex = db.Column(db.String(9), default="#161618")
    image_url = db.Column(db.String(1000), default="")
    stock = db.Column(db.Integer, default=0)
    position = db.Column(db.Integer, default=0)


class ProductPhoto(db.Model):
    """A photograph that belongs to a product, optionally to one colourway.

    kind: "flat" (the garment on its own), "worn" (on the body, always a matted
    cut-out) or "detail" (a close-up). The owner adds them from the admin form.
    """
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    colour_id = db.Column(db.Integer, db.ForeignKey("product_colour.id"), nullable=True)
    kind = db.Column(db.String(12), default="flat", nullable=False)
    image_url = db.Column(db.String(1000), default="")
    position = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


def card_shots(product):
    """The photographs a card can flip through: one per colourway, in order."""
    shots = []
    for colour in getattr(product, "colours", []) or []:
        url = colour.image_url or product.image_url
        if url and url not in shots:
            shots.append(url)
    if not shots and product.image_url:
        shots.append(product.image_url)
    return shots


def extra_colour_names(product):
    """Colours on the product that are not in the known palette, for the fallback field."""
    known = {name.lower() for name, _ in KNOWN_COLOURS}
    return ", ".join(c.name for c in getattr(product, "colours", []) if c.name.lower() not in known)


def product_photos(product):
    """Every photograph on a product, in the order the owner set."""
    if not getattr(product, "id", None):
        return []
    return ProductPhoto.query.filter_by(product_id=product.id) \
        .order_by(ProductPhoto.position, ProductPhoto.id).all()


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(160), nullable=False)
    phone = db.Column(db.String(40), nullable=False)
    address = db.Column(db.Text, nullable=False)
    notes = db.Column(db.Text, default="")
    status = db.Column(db.String(30), default="new", nullable=False)
    total = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship("OrderItem", backref="order", cascade="all, delete-orphan", lazy=True)


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=True)
    product_name = db.Column(db.String(160), nullable=False)
    size = db.Column(db.String(20), nullable=False)
    colour = db.Column(db.String(40), default="")
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)

    @property
    def image_url(self):
        # the photograph of the colourway that was actually bought
        if not self.product_id:
            return ""
        product = db.session.get(Product, self.product_id)
        if not product:
            return ""
        if self.colour and product.colours:
            variant = product.colour_for(self.colour)
            if variant and variant.image_url:
                return variant.image_url
        return product.image_url or ""


@login_manager.user_loader
def load_user(user_id):
    try:
        if user_id.startswith("c"):
            return db.session.get(Customer, int(user_id[1:]))
        return db.session.get(User, int(user_id))
    except (ValueError, TypeError):
        return None


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        return view(*args, **kwargs)
    return wrapped


def sync_catalogue():
    """Make the database match catalogue.py exactly, on every boot.

    Idempotent: upserts each product by slug, rebuilds its colourways, and
    retires any product that is no longer in the catalogue. Safe to run on a
    fresh database and on the live one, which still holds rows from the first
    demo seed with /static/uploads image paths.
    """
    from catalogue import PRODUCTS as SEED_PRODUCTS
    wanted = {entry["slug"] for entry in SEED_PRODUCTS}
    for entry in SEED_PRODUCTS:
        product = Product.query.filter_by(slug=entry["slug"]).first()
        if product is None:
            # every NOT NULL column has to be set before the INSERT, so build the
            # row complete and only then add it
            product = Product(source="catalogue", slug=entry["slug"], name=entry["name"],
                              description=entry["description"], category=entry["category"],
                              price=entry["price"], sizes=entry["sizes"], stock=entry["stock"],
                              image_url=entry["image"], is_active=True)
            db.session.add(product)
            db.session.flush()
        else:
            product.source = "catalogue"
            product.name = entry["name"]
            product.category = entry["category"]
            product.price = entry["price"]
            product.description = entry["description"]
            product.sizes = entry["sizes"]
            product.stock = entry["stock"]
            if not (product.image_url or "").startswith("/media/"):
                product.image_url = entry["image"]
            product.is_active = True
        ProductColour.query.filter_by(product_id=product.id).delete()
        for i, colour in enumerate(entry["colours"]):
            db.session.add(ProductColour(product_id=product.id, name=colour["name"],
                                         hex=colour["hex"], image_url=colour["image"],
                                         stock=colour["stock"], position=i))
    db.session.flush()
    for product in Product.query.filter(~Product.slug.in_(wanted),
                                         Product.source == "catalogue").all():
        if OrderItem.query.filter_by(product_id=product.id).count():
            product.is_active = False
        else:
            ProductColour.query.filter_by(product_id=product.id).delete()
            db.session.delete(product)
    db.session.commit()


def create_app():
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=stable_secret_key(),
        SQLALCHEMY_DATABASE_URI=database_uri(),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "false").lower() == "true",
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        SHOP_WHATSAPP=os.getenv("SHOP_WHATSAPP", "+201000000000"),
        SHOP_EMAIL=os.getenv("SHOP_EMAIL", "hello@beyondtheriff.com"),
        SHOP_INSTAGRAM=os.getenv("SHOP_INSTAGRAM", "@beyondtheriff"),
    )
    db.init_app(app)
    login_manager.init_app(app)
    # Sessions must survive a restart and a browser sent to the background.
    # Without a remembered cookie Flask-Login writes a session cookie with no
    # expiry, which a phone drops as soon as the tab is discarded - that is the
    # logout he kept hitting. The key is stable (see stable_secret_key), so the
    # cookie stays valid across restarts and redeploys.
    app.config.update(
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        REMEMBER_COOKIE_DURATION=timedelta(days=30),
        REMEMBER_COOKIE_HTTPONLY=True,
        REMEMBER_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_HTTPONLY=True,
    )
    app.jinja_env.globals["card_shots"] = card_shots
    app.jinja_env.filters["card_shots"] = card_shots
    login_manager.login_view = "admin_login"
    login_manager.login_message = "Please sign in to access the admin area."
    csrf.init_app(app)
    limiter.init_app(app)
    login_manager.session_protection = "strong"

    @app.before_request
    def resolve_language():
        requested = request.args.get("lang")
        if requested in ("en", "ar"):
            session["lang"] = requested
        lang = session.get("lang", "en")
        return None

    @app.context_processor
    def inject_globals():
        cart = session.get("cart", {})
        lang = session.get("lang", "en")
        customer = current_user if isinstance(current_user, Customer) else None
        admin_user = current_user if isinstance(current_user, User) else None

        def lang_url(code):
            return request.path + "?lang=" + code

        return {
            "cart_count": sum(int(item.get("quantity", 0)) for item in cart.values()),
            "now_year": datetime.utcnow().year,
            "customer": customer,
            "admin_user": admin_user,
            "lang": lang,
            "dir": "rtl" if lang == "ar" else "ltr",
            "t": t,
            "lang_url": lang_url,
            "status_label": lambda status: translate("status_" + status, lang),
            "shop_whatsapp": app.config["SHOP_WHATSAPP"],
            "shop_email": app.config["SHOP_EMAIL"],
            "shop_instagram": app.config["SHOP_INSTAGRAM"],
        }

    @app.template_filter("money")
    def money_filter(value):
        try:
            amount = Decimal(str(value))
        except Exception:
            return "EGP —"
        if amount == amount.to_integral_value():
            return "EGP {:,}".format(int(amount))
        return "EGP {:,.2f}".format(amount)

    @app.route("/")
    def index():
        products = Product.query.filter_by(is_active=True).order_by(Product.created_at.desc()).all()
        return render_template("index.html", products=products)

    @app.route("/media/<int:image_id>")
    def media(image_id):
        """Serve an uploaded product photograph from the database."""
        image = db.session.get(ProductImage, image_id)
        if not image:
            abort(404)
        response = app.response_class(image.data, mimetype=image.mime or "image/jpeg")
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

    @app.route("/product/<slug>")
    def product_detail(slug):
        product = Product.query.filter_by(slug=slug, is_active=True).first_or_404()
        catalogue = Product.query.filter_by(is_active=True).order_by(Product.created_at.desc()).all()
        position = [item.id for item in catalogue].index(product.id) + 1
        others = [item for item in catalogue if item.id != product.id][:3]
        art_dark = f"static/img/art/{product.slug}-dark.png"
        art_light = f"static/img/art/{product.slug}-light.png"
        has_art = os.path.exists(os.path.join(app.root_path, art_light))
        extra_photos = ProductPhoto.query.filter_by(product_id=product.id) \
            .order_by(ProductPhoto.position, ProductPhoto.id).all()
        flat_extra = [p.image_url for p in extra_photos if p.kind == "flat" and p.image_url]
        detail_photos = [p.image_url for p in extra_photos if p.kind == "detail" and p.image_url]
        worn_photos = [p for p in extra_photos if p.kind == "worn" and p.image_url]
        worn_for_product = next((p.image_url for p in worn_photos if not p.colour_id), "")
        for colour in product.colours:
            # the colour's own photograph first, then the product's, then the rest
            own = colour.image_url or product.image_url
            gallery = []
            for url in [own] + flat_extra + detail_photos:
                if url and url not in gallery:
                    gallery.append(url)
            colour.photo_url = own or ""
            colour.gallery = gallery
            body = next((p.image_url for p in worn_photos if p.colour_id == colour.id), "")
            cut = bool(body)
            if not body:
                body = worn_for_product
                cut = bool(body)
            if not body:
                base = os.path.basename(colour.image_url or "").rsplit(".", 1)[0]
                if base:
                    # a matted cut-out (alpha, no backdrop) wins over the studio frame
                    candidate = f"static/img/body-cut/body-{base}.webp"
                    full = os.path.join(app.root_path, candidate)
                    if os.path.exists(full):
                        # the URL carries the file's own stamp: a cached miss on an
                        # old name can never outlive the file it was a miss for
                        body = f"/{candidate}?v={int(os.path.getmtime(full))}"
                        cut = True
                    # the older static/img/body/*.jpg files are composites: a flat
                    # photograph pasted onto a model. They read as a ghosted flat
                    # image lying over the model, so they are not offered as an
                    # on-the-body view at all. Only a real cut-out is.
            colour.body_image = body or ""
            colour.body_cut = cut
        body_default = next((c.body_image for c in product.colours if c.body_image), "")
        if not body_default and product.image_url:
            # a product with no colourways still gets its on-body view when a matte exists
            base = os.path.basename(product.image_url or "").rsplit(".", 1)[0]
            candidate = f"static/img/body-cut/body-{base}.webp"
            full = os.path.join(app.root_path, candidate)
            if os.path.exists(full):
                body_default = f"/{candidate}?v={int(os.path.getmtime(full))}"
        has_body = bool(body_default) or any(getattr(colour, "body_image", "") for colour in product.colours)
        return render_template("product.html", product=product, position=position, has_body=has_body,
                               body_default=body_default,
                               catalogue_size=len(catalogue), others=others,
                               colourways=product.colours,
                               art_dark=f"/{art_dark}" if has_art else "",
                               art_light=f"/{art_light}" if has_art else "")

    @app.post("/cart/add/<int:product_id>")
    def add_to_cart(product_id):
        product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
        size = request.form.get("size", "").strip().upper()
        quantity = max(1, min(int(request.form.get("quantity", 1) or 1), 10))
        allowed_sizes = [s.strip() for s in (product.sizes or "").split(",") if s.strip()]
        if size not in allowed_sizes:
            flash(t("err_size"), "error")
            return redirect(request.referrer or url_for("index"))
        if product.colours:
            variant = product.colour_for(request.form.get("colour", ""))
            if variant is None:
                flash(t("err_colour"), "error")
                return redirect(request.referrer or url_for("index"))
            colour_name, colour_hex = variant.name, variant.hex or ""
            available = variant.stock or 0
            image_url = variant.image_url or product.image_url or ""
        else:
            colour_name, colour_hex = "", ""
            available = product.stock or 0
            image_url = product.image_url or ""
        if available < quantity:
            flash(t("err_stock"), "error")
            return redirect(request.referrer or url_for("index"))
        cart = session.get("cart", {})
        key = f"{product.id}:{size}:{colour_name}"
        current_qty = int(cart.get(key, {}).get("quantity", 0))
        if current_qty + quantity > available:
            flash(t("err_stock"), "error")
            return redirect(request.referrer or url_for("index"))
        cart[key] = {"product_id": product.id, "name": product.name, "price": str(product.price),
                     "size": size, "colour": colour_name, "colour_hex": colour_hex,
                     "quantity": current_qty + quantity, "image_url": image_url, "stock": available}
        session["cart"] = cart
        flash(t("msg_added", name=product.name), "success")
        return redirect(request.referrer or url_for("index"))

    @app.route("/cart")
    def cart():
        cart_items = []
        subtotal = Decimal("0.00")
        for key, item in session.get("cart", {}).items():
            price = Decimal(str(item["price"]))
            qty = int(item["quantity"])
            subtotal += price * qty
            cart_items.append({**item, "key": key, "price": price, "line_total": price * qty})
        return render_template("cart.html", items=cart_items, subtotal=subtotal)

    @app.post("/cart/update")
    def update_cart():
        cart = session.get("cart", {})
        key = request.form.get("key", "")
        action = request.form.get("action", "update")
        if key in cart:
            if action == "remove":
                cart.pop(key)
            else:
                try:
                    qty = max(1, min(int(request.form.get("quantity", 1)), 10))
                    product = db.session.get(Product, int(cart[key]["product_id"]))
                    available = int(cart[key].get("stock", product.stock if product else 0))
                    if not product or qty > available:
                        flash("Requested quantity is not available.", "error")
                    else:
                        cart[key]["quantity"] = qty
                except (ValueError, TypeError):
                    flash("Invalid quantity.", "error")
        session["cart"] = cart
        return redirect(url_for("cart"))

    @app.route("/checkout", methods=["GET", "POST"])
    def checkout():
        cart = session.get("cart", {})
        if not cart:
            flash(t("err_cart_empty"), "error")
            return redirect(url_for("index"))
        lines, total = [], Decimal("0.00")
        for key, item in cart.items():
            product = db.session.get(Product, int(item["product_id"]))
            qty = int(item["quantity"])
            variant = product.colour_for(item.get("colour")) if (product and product.colours) else None
            available = variant.stock if variant else (product.stock if product else 0)
            if not product or not product.is_active or qty > available:
                flash(f"{item['name']} is no longer available in that quantity.", "error")
                return redirect(url_for("cart"))
            price = Decimal(str(product.price))
            total += price * qty
            lines.append((product, item["size"], item.get("colour", ""), qty, price, variant))
        if request.method == "POST":
            name = request.form.get("customer_name", "").strip()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip()
            notes = request.form.get("notes", "").strip()
            if not name or not phone or not address:
                flash(t("err_required"), "error")
                return render_template("checkout.html", total=total, lines=lines)
            order = Order(customer_name=name, phone=phone, address=address, notes=notes,
                          total=total, status="new")
            if isinstance(current_user, Customer):
                order.customer_id = current_user.id
            db.session.add(order)
            for product, size, colour_name, qty, price, _variant in lines:
                variant = product.colour_for(colour_name) if product.colours else None
                if variant:
                    variant.stock = max(0, (variant.stock or 0) - qty)
                product.stock = max(0, (product.stock or 0) - qty)
                db.session.add(OrderItem(order=order, product_id=product.id, product_name=product.name,
                                         size=size, colour=colour_name, quantity=qty, unit_price=price))
            db.session.commit()
            session["cart"] = {}
            return render_template("order_success.html", order=order)
        return render_template("checkout.html", total=total, lines=lines)

    # ---------------- customer accounts ----------------
    def customer_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not isinstance(current_user, Customer):
                flash(t("err_customer_only"), "error")
                return redirect(url_for("account_login", next=request.path))
            return view(*args, **kwargs)
        return wrapped

    def link_orders_to(customer):
        """Claim guest orders placed with the same phone number."""
        digits = normalize_phone(customer.phone)
        if not digits:
            return
        changed = False
        for order in Order.query.filter(Order.customer_id.is_(None)).all():
            if normalize_phone(order.phone) == digits:
                order.customer_id = customer.id
                changed = True
        if changed:
            db.session.commit()

    @app.route("/account/login", methods=["GET", "POST"])
    @limiter.limit("15 per minute", methods=["POST"])
    def account_login():
        if isinstance(current_user, Customer):
            return redirect(url_for("account_orders"))
        error = None
        email_value = ""
        if request.method == "POST":
            email_value = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            customer = Customer.query.filter_by(email=email_value).first()
            if customer and customer.check_password(password):
                cart = session.get("cart")
                language = session.get("lang")
                session.clear()
                if cart:
                    session["cart"] = cart
                if language:
                    session["lang"] = language
                login_user(customer, remember=True, fresh=True)
                flash(t("msg_signed_in"), "success")
                target = request.args.get("next") or request.form.get("next")
                if target and target.startswith("/") and not target.startswith("//"):
                    return redirect(target)
                return redirect(url_for("account_orders"))
            error = t("err_credentials")
        return render_template("account/login.html", error=error, email_value=email_value)

    @app.route("/account/register", methods=["GET", "POST"])
    @limiter.limit("10 per minute", methods=["POST"])
    def account_register():
        if isinstance(current_user, Customer):
            return redirect(url_for("account_orders"))
        errors = {}
        form = {"name": "", "email": "", "phone": ""}
        if request.method == "POST":
            form = {key: request.form.get(key, "").strip() for key in ("name", "email", "phone")}
            form["email"] = form["email"].lower()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm", "")
            if not form["name"] or not form["email"] or not form["phone"] or not password:
                errors["form"] = t("err_required")
            if form["email"] and not EMAIL_RE.match(form["email"]):
                errors["email"] = t("err_email")
            if form["phone"] and len(normalize_phone(form["phone"])) < 10:
                errors["phone"] = t("err_phone")
            if password and len(password) < 8:
                errors["password"] = t("err_password_short")
            elif password and not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
                errors["password"] = t("err_password_rules")
            if password and confirm and password != confirm:
                errors["confirm"] = t("err_password_match")
            if not errors and Customer.query.filter_by(email=form["email"]).first():
                errors["email"] = t("err_email_taken")
            if not errors:
                customer = Customer(name=form["name"], email=form["email"], phone=form["phone"])
                customer.set_password(password)
                db.session.add(customer)
                db.session.commit()
                link_orders_to(customer)
                cart = session.get("cart")
                language = session.get("lang")
                session.clear()
                if cart:
                    session["cart"] = cart
                if language:
                    session["lang"] = language
                login_user(customer, remember=True, fresh=True)
                flash(t("msg_registered"), "success")
                return redirect(url_for("account_orders"))
        return render_template("account/register.html", errors=errors, form=form)

    @app.post("/account/logout")
    def account_logout():
        if isinstance(current_user, Customer):
            logout_user()
            flash(t("msg_signed_out"), "success")
        return redirect(url_for("index"))

    @app.route("/account")
    @customer_required
    def account_orders():
        digits = normalize_phone(current_user.phone)
        mine = Order.query.filter_by(customer_id=current_user.id).all()
        seen = {order.id for order in mine}
        loose = [order for order in Order.query.filter(Order.customer_id.is_(None)).all()
                 if normalize_phone(order.phone) == digits and order.id not in seen]
        orders = sorted(mine + loose, key=lambda order: order.created_at, reverse=True)
        return render_template("account/orders.html", orders=orders)

    @app.route("/styleguide")
    def styleguide():
        if not (app.debug or os.getenv("STYLEGUIDE") == "1"):
            abort(404)
        return render_template("styleguide.html")

    @app.route("/about")
    def about():
        return render_template("about.html")

    @app.route("/contact")
    def contact():
        return render_template("contact.html")

    @app.route("/health")
    def health():
        # build + catalogue counters so the running commit and the live row
        # count can be read straight off the deployed site
        try:
            db.session.execute(text("SELECT 1"))
            from catalogue import PRODUCTS as EXPECTED
            return {"status": "ok", "database": "connected",
                    "build": "2026-12-24.clean-cutouts.30",
                    "catalogue_expected": len(EXPECTED),
                    "products_in_db": Product.query.count(),
                    "colourways_in_db": ProductColour.query.count(),
                    "admin_users": User.query.count(),
                    "db_backend": db.engine.url.get_backend_name(),
                    "db_url_from_env": bool(os.getenv("DATABASE_URL")),
                    "admin_bootstrap": app.config.get("ADMIN_BOOTSTRAP", ""),
                    "secret_key_source": app.config.get("SECRET_KEY_SOURCE", ""),
                    "secret_key_id": app.config.get("SECRET_KEY_ID", ""),
                    "secret_key_from_env": bool(os.getenv("SECRET_KEY")),
                    "catalogue_error": (app.config.get("CATALOGUE_SYNC_ERROR") or "")[:300]}
        except Exception:
            return {"status": "error", "database": "unavailable"}, 503

    @app.route("/admin/login", methods=["GET", "POST"])
    @limiter.limit("5 per minute; 20 per hour", methods=["POST"])
    def admin_login():
        if current_user.is_authenticated:
            return redirect(url_for("admin_dashboard"))
        if request.method == "POST":
            user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
            if user and user.check_password(request.form.get("password", "")):
                session.clear()
                login_user(user, remember=True, fresh=True)
                return redirect(url_for("admin_dashboard"))
            flash("Incorrect username or password.", "error")
        return render_template("admin/login.html")

    @app.route("/admin/logout", methods=["POST"])
    @admin_required
    def admin_logout():
        logout_user()
        flash("You have been signed out.", "success")
        return redirect(url_for("index"))

    @app.route("/admin/account", methods=["GET", "POST"])
    @admin_required
    def admin_account():
        if request.method == "POST":
            current_password = request.form.get("current_password", "")
            new_password = request.form.get("new_password", "")
            confirm_password = request.form.get("confirm_password", "")
            if not current_user.check_password(current_password):
                flash("Current password is incorrect.", "error")
            elif len(new_password) < 12:
                flash("New password must be at least 12 characters long.", "error")
            elif new_password != confirm_password:
                flash("New password confirmation does not match.", "error")
            elif current_user.check_password(new_password):
                flash("Choose a password different from your current password.", "error")
            else:
                current_user.set_password(new_password)
                db.session.commit()
                session.clear()
                login_user(current_user, remember=True, fresh=True)
                flash("Your admin password has been updated.", "success")
                return redirect(url_for("admin_account"))
        return render_template("admin/account.html")

    @app.route("/admin")
    @admin_required
    def admin_dashboard():
        return render_template("admin/dashboard.html",
            products_count=Product.query.count(),
            orders_count=Order.query.count(),
            new_orders=Order.query.filter_by(status="new").count(),
            recent_orders=Order.query.order_by(Order.created_at.desc()).limit(8).all())

    @app.route("/admin/products")
    @admin_required
    def admin_products():
        products = Product.query.order_by(Product.created_at.desc()).all()
        return render_template("admin/products.html", products=products)

    @app.route("/admin/products/new", methods=["GET", "POST"])
    @app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
    @admin_required
    def admin_product_form(product_id=None):
        product = db.session.get(Product, product_id) if product_id else Product()
        if product_id and not product:
            abort(404)
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            slug = request.form.get("slug", "").strip().lower()
            try:
                price = Decimal(request.form.get("price", "0"))
                stock = max(0, int(request.form.get("stock", "0")))
            except Exception:
                flash("Enter a valid price and stock quantity.", "error")
                return render_template("admin/product_form.html", product=product, photos=product_photos(product), palette=KNOWN_COLOURS, extras=extra_colour_names(product))
            if not name or not slug or price < 0:
                flash("Product name, URL slug and a valid price are required.", "error")
                return render_template("admin/product_form.html", product=product, photos=product_photos(product), palette=KNOWN_COLOURS, extras=extra_colour_names(product))
            existing = Product.query.filter_by(slug=slug).first()
            if existing and existing.id != product.id:
                flash("That URL slug is already in use.", "error")
                return render_template("admin/product_form.html", product=product, photos=product_photos(product), palette=KNOWN_COLOURS, extras=extra_colour_names(product))
            product.name = name
            product.slug = slug
            product.description = request.form.get("description", "").strip()
            product.category = request.form.get("category", "graphic")
            product.price = price
            uploaded_image = request.files.get("product_image")
            if uploaded_image and uploaded_image.filename:
                allowed_extensions = {"jpg", "jpeg", "png", "webp"}
                safe_name = secure_filename(uploaded_image.filename)
                extension = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
                if extension not in allowed_extensions:
                    flash("Use a JPG, PNG or WEBP product image.", "error")
                    return render_template("admin/product_form.html", product=product, photos=product_photos(product), palette=KNOWN_COLOURS, extras=extra_colour_names(product))
                product.image_url = store_product_image(uploaded_image)
            elif request.form.get("image_url", "").strip():
                product.image_url = request.form.get("image_url", "").strip()
            colour_names = []
            for name in request.form.getlist("colour_pick") + \
                    request.form.get("colour_other", "").split(","):
                name = (name or "").strip()
                if name and name.lower() not in [n.lower() for n in colour_names]:
                    colour_names.append(name)
            if colour_names:
                known = {"black": "#161618", "bone": "#E7E0D2", "rust": "#7A2C20",
                         "white": "#F4F1EA", "cream": "#EDE6D8", "grey": "#6E655A",
                         "gray": "#6E655A", "navy": "#1B2436", "olive": "#4A4E36"}
                existing_by_name = {c.name.lower(): c for c in product.colours}
                keep = []
                for index, colour_name in enumerate(colour_names):
                    row = existing_by_name.get(colour_name.lower())
                    if row is None:
                        row = ProductColour(name=colour_name,
                                            hex=known.get(colour_name.lower(), "#161618"),
                                            stock=stock, position=index)
                        product.colours.append(row)
                    row.position = index
                    if index == 0 and uploaded_image and uploaded_image.filename:
                        row.image_url = product.image_url
                    keep.append(row)
                for row in list(product.colours):
                    if row not in keep:
                        product.colours.remove(row)
            elif not product.colours and product.image_url:
                product.colours.append(ProductColour(name="Black", hex="#161618",
                                                     image_url=product.image_url,
                                                     stock=stock, position=0))
            product.garment = request.form.get("garment", "tee")
            product.fit_note = request.form.get("fit_note", "").strip()
            product.sizes = request.form.get("sizes", "S,M,L,XL").strip()
            product.stock = stock
            product.is_active = request.form.get("is_active") == "on"
            db.session.add(product)
            db.session.flush()  # colour rows need ids before photographs can point at them

            photo_errors = []
            highest = db.session.query(db.func.max(ProductPhoto.position)) \
                .filter(ProductPhoto.product_id == product.id).scalar()
            position = int(highest or 0) + 1

            def add_photo(kind, url, colour_id=None):
                nonlocal position
                db.session.add(ProductPhoto(product_id=product.id, colour_id=colour_id,
                                            kind=kind, image_url=url, position=position))
                position += 1

            # a photograph of its own for each colourway
            for row in list(product.colours):
                upload = request.files.get(f"colour_photo__{row.name}")
                if upload and upload.filename:
                    url = store_product_image(upload)
                    if url:
                        row.image_url = url
            # worn photographs are matted on the way in: the page never gets a rectangle
            for upload in request.files.getlist("photos_worn"):
                if upload and upload.filename:
                    try:
                        add_photo("worn", store_worn_image(upload))
                    except ValueError as exc:
                        photo_errors.append(str(exc))
            for field, kind in (("photos_flat", "flat"), ("photos_detail", "detail")):
                for upload in request.files.getlist(field):
                    if upload and upload.filename:
                        url = store_product_image(upload)
                        if url:
                            add_photo(kind, url)
            for raw_id in request.form.getlist("delete_photo"):
                try:
                    photo_id = int(raw_id)
                except (TypeError, ValueError):
                    continue
                row = db.session.get(ProductPhoto, photo_id)
                if row and row.product_id == product.id:
                    db.session.delete(row)
            db.session.commit()
            if photo_errors:
                for message in photo_errors:
                    flash(message, "error")
                flash("Everything else on the product was saved.", "success")
                return redirect(url_for("admin_product_form", product_id=product.id))
            flash("Product saved.", "success")
            return redirect(url_for("admin_product_form", product_id=product.id))
        return render_template("admin/product_form.html", product=product, photos=product_photos(product), palette=KNOWN_COLOURS, extras=extra_colour_names(product))

    @app.post("/admin/products/<int:product_id>/rebuild-body")
    @admin_required
    def admin_rebuild_body(product_id):
        db.session.get(Product, product_id) or abort(404)
        flash("The on-body view is not available for uploaded photographs yet.", "error")
        return redirect(url_for("admin_product_form", product_id=product_id))

    @app.post("/admin/products/<int:product_id>/delete")
    @admin_required
    def admin_product_delete(product_id):
        product = db.session.get(Product, product_id) or abort(404)
        # Keep historical order lines while removing the product reference.
        OrderItem.query.filter_by(product_id=product.id).update({"product_id": None})
        db.session.delete(product)
        db.session.commit()
        flash("Product deleted.", "success")
        return redirect(url_for("admin_products"))

    @app.route("/admin/orders")
    @admin_required
    def admin_orders():
        orders = Order.query.order_by(Order.created_at.desc()).all()
        return render_template("admin/orders.html", orders=orders)

    @app.route("/admin/orders/<int:order_id>", methods=["GET", "POST"])
    @admin_required
    def admin_order_detail(order_id):
        order = db.session.get(Order, order_id) or abort(404)
        if request.method == "POST":
            status = request.form.get("status", "")
            if status not in {"new", "confirmed", "processing", "shipped", "completed", "cancelled"}:
                flash("Invalid order status.", "error")
            else:
                order.status = status
                db.session.commit()
                flash("Order status updated.", "success")
                return redirect(url_for("admin_order_detail", order_id=order.id))
        return render_template("admin/order_detail.html", order=order)

    with app.app_context():
        db.create_all()
        # additive migration for databases created before customer accounts
        try:
            inspector = db.inspect(db.engine)
            columns = [column["name"] for column in inspector.get_columns("order")]
            if "customer_id" not in columns:
                db.session.execute(text('ALTER TABLE "order" ADD COLUMN customer_id INTEGER'))
                db.session.commit()
            product_columns = [column["name"] for column in inspector.get_columns("product")]
            if "source" not in product_columns:
                db.session.execute(text("ALTER TABLE product ADD COLUMN source VARCHAR(20) DEFAULT 'owner'"))
                db.session.commit()
            if "garment" not in product_columns:
                db.session.execute(text("ALTER TABLE product ADD COLUMN garment VARCHAR(20) DEFAULT 'tee'"))
                db.session.commit()
            if "fit_note" not in product_columns:
                db.session.execute(text("ALTER TABLE product ADD COLUMN fit_note TEXT"))
                db.session.commit()
            item_columns = [column["name"] for column in inspector.get_columns("order_item")]
            if "colour" not in item_columns:
                db.session.execute(text("ALTER TABLE order_item ADD COLUMN colour VARCHAR(40) DEFAULT ''"))
                db.session.commit()
        except Exception:
            db.session.rollback()
        # --- session key: one value for every container and every restart ---------
        # A key that is generated per process, or derived from an environment
        # variable that the platform may set per container, invalidates every
        # session whenever a request lands somewhere else or the app restarts.
        # Storing it in the database the shop already uses makes it identical
        # everywhere, with no dashboard access needed.
        try:
            stored = db.session.get(Setting, "session.key")
            if stored is None or not stored.value:
                stored = Setting(key="session.key", value=secrets.token_hex(32))
                db.session.add(stored)
                try:
                    db.session.commit()
                except Exception:
                    db.session.rollback()
                    stored = db.session.get(Setting, "session.key")
            if stored is not None and stored.value:
                app.secret_key = stored.value
                app.config["SECRET_KEY_SOURCE"] = "database"
            else:
                app.secret_key = stable_secret_key()
                app.config["SECRET_KEY_SOURCE"] = "derived"
        except Exception:
            db.session.rollback()
            app.secret_key = stable_secret_key()
            app.config["SECRET_KEY_SOURCE"] = "derived (database unavailable)"
        app.config["SECRET_KEY_ID"] = hashlib.sha256(
            str(app.secret_key).encode("utf-8")).hexdigest()[:6]

        # --- admin bootstrap: the shop must always have an owner -----------------
        # Create only if missing. An existing owner's password is never converged
        # to ADMIN_PASSWORD on boot: that would silently undo a password he set in
        # /admin/account every time the host redeploys.
        admin_username = os.getenv("ADMIN_USERNAME", "admin")
        admin_password = os.getenv("ADMIN_PASSWORD", "")
        admin_action = ""
        try:
            existing = User.query.filter_by(username=admin_username).first()
            if existing is None:
                admin = User(username=admin_username)
                if admin_password:
                    admin.set_password(admin_password)
                    admin_action = "created from ADMIN_PASSWORD"
                else:
                    admin_action = "no owner: ADMIN_PASSWORD is not set"
                db.session.add(admin)
            else:
                # create-only: an existing owner's password is never touched, so
                # whatever he sets in /admin/account survives every redeploy
                admin_action = "owner ok"
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            admin_action = f"failed: {type(exc).__name__}: {exc}"
            app.logger.exception("admin bootstrap failed")
        app.config["ADMIN_BOOTSTRAP"] = admin_action
        # one-off: remove the throwaway customer used to prove the session fix
        try:
            if db.session.get(Setting, "cleanup.session-test.v1") is None:
                stray = Customer.query.filter_by(email="session-test@beyondtheriff.test").first()
                if stray is not None:
                    db.session.delete(stray)
                db.session.add(Setting(key="cleanup.session-test.v1", value="removed the session test customer"))
                db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("session test cleanup failed")
        app.config["ASSET_V"] = asset_version()
        try:
            sync_catalogue()
            app.config["CATALOGUE_SYNC_ERROR"] = ""
        except Exception as exc:
            db.session.rollback()
            app.config["CATALOGUE_SYNC_ERROR"] = f"{type(exc).__name__}: {exc}"
            app.logger.exception("catalogue sync failed; serving what the database has")
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=False)
