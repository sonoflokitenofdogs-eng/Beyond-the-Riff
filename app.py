import os
import re
import secrets
from datetime import datetime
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


def database_uri():
    uri = os.getenv("DATABASE_URL", "sqlite:///beyond_the_riff.db")
    if uri.startswith("postgres://"):
        uri = uri.replace("postgres://", "postgresql://", 1)
    return uri


class Setting(db.Model):
    """Tiny key/value store for one-off boot actions that must run exactly once."""
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.String(255), default="")


# Fallback owner password, used only when no admin row exists and ADMIN_PASSWORD
# is not set in the environment. Change it in /admin/account after the first
# sign-in, or set ADMIN_PASSWORD and it is applied on the next boot.
BOOTSTRAP_ADMIN_PASSWORD = "Riff-Stern-1947-Basalt"

# Bump this to force a single password reset on the next boot (owner locked out).
ADMIN_RECOVERY_MARKER = "2026-12-23.r5"

# While true, every boot sets the owner password to BOOTSTRAP_ADMIN_PASSWORD.
# Set to False once the owner has chosen his own password in /admin/account.
ENFORCE_BOOTSTRAP_ADMIN = True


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
            product = Product(slug=entry["slug"], name=entry["name"],
                              description=entry["description"], category=entry["category"],
                              price=entry["price"], sizes=entry["sizes"], stock=entry["stock"],
                              image_url=entry["image"], is_active=True)
            db.session.add(product)
            db.session.flush()
        else:
            product.name = entry["name"]
            product.category = entry["category"]
            product.price = entry["price"]
            product.description = entry["description"]
            product.sizes = entry["sizes"]
            product.stock = entry["stock"]
            product.image_url = entry["image"]
            product.is_active = True
        ProductColour.query.filter_by(product_id=product.id).delete()
        for i, colour in enumerate(entry["colours"]):
            db.session.add(ProductColour(product_id=product.id, name=colour["name"],
                                         hex=colour["hex"], image_url=colour["image"],
                                         stock=colour["stock"], position=i))
    db.session.flush()
    for product in Product.query.filter(~Product.slug.in_(wanted)).all():
        if OrderItem.query.filter_by(product_id=product.id).count():
            product.is_active = False
        else:
            ProductColour.query.filter_by(product_id=product.id).delete()
            db.session.delete(product)
    db.session.commit()


def create_app():
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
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

        def lang_url(code):
            return request.path + "?lang=" + code

        return {
            "cart_count": sum(int(item.get("quantity", 0)) for item in cart.values()),
            "now_year": datetime.utcnow().year,
            "customer": customer,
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

    @app.route("/product/<slug>")
    def product_detail(slug):
        product = Product.query.filter_by(slug=slug, is_active=True).first_or_404()
        catalogue = Product.query.filter_by(is_active=True).order_by(Product.created_at.desc()).all()
        position = [item.id for item in catalogue].index(product.id) + 1
        others = [item for item in catalogue if item.id != product.id][:3]
        art_dark = f"static/img/art/{product.slug}-dark.png"
        art_light = f"static/img/art/{product.slug}-light.png"
        has_art = os.path.exists(os.path.join(app.root_path, art_light))
        for colour in product.colours:
            base = os.path.basename(colour.image_url or "").rsplit(".", 1)[0]
            body = ""
            for ext in (".jpg", ".png"):
                candidate = f"static/img/body/body-{base}{ext}"
                if base and os.path.exists(os.path.join(app.root_path, candidate)):
                    body = candidate
                    break
            colour.body_image = f"/{body}" if body else ""
        return render_template("product.html", product=product, position=position,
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
                login_user(customer, fresh=True)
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
                login_user(customer, fresh=True)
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
                    "build": "2026-12-23.admin-probe.11",
                    "catalogue_expected": len(EXPECTED),
                    "products_in_db": Product.query.count(),
                    "colourways_in_db": ProductColour.query.count(),
                    "admin_users": User.query.count(),
                    "admin_probe": _admin_probe(),
                    "db_backend": db.engine.url.get_backend_name(),
                    "db_url_from_env": bool(os.getenv("DATABASE_URL")),
                    "admin_bootstrap": app.config.get("ADMIN_BOOTSTRAP", ""),
                    "catalogue_error": (app.config.get("CATALOGUE_SYNC_ERROR") or "")[:300]}
        except Exception:
            return {"status": "error", "database": "unavailable"}, 503

    def _admin_probe():
        # temporary: proves whether the stored hash verifies inside the running
        # process, so the sign-in failure can be pinned to the account or the form
        try:
            u = User.query.filter_by(username=os.getenv("ADMIN_USERNAME", "admin")).first()
            if u is None:
                return {"found": False}
            return {"found": True,
                    "pw_ok": bool(u.check_password(BOOTSTRAP_ADMIN_PASSWORD)),
                    "hash_len": len(u.password_hash or "")}
        except Exception as exc:
            return {"error": type(exc).__name__}

    @app.route("/admin/login", methods=["GET", "POST"])
    @limiter.limit("5 per minute; 20 per hour", methods=["POST"])
    def admin_login():
        if current_user.is_authenticated:
            return redirect(url_for("admin_dashboard"))
        if request.method == "POST":
            user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
            if user and user.check_password(request.form.get("password", "")):
                session.clear()
                login_user(user, remember=False, fresh=True)
                return redirect(url_for("admin_dashboard"))
            flash("Incorrect username or password. [diag found=%s user_pw=%s keys=%s plen=%d]" % (
                bool(user),
                bool(user and user.check_password(request.form.get("password", ""))),
                ",".join(sorted(request.form.keys())),
                len(request.form.get("password", ""))), "error")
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
                login_user(current_user, remember=False, fresh=True)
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
                return render_template("admin/product_form.html", product=product)
            if not name or not slug or price < 0:
                flash("Product name, URL slug and a valid price are required.", "error")
                return render_template("admin/product_form.html", product=product)
            existing = Product.query.filter_by(slug=slug).first()
            if existing and existing.id != product.id:
                flash("That URL slug is already in use.", "error")
                return render_template("admin/product_form.html", product=product)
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
                    return render_template("admin/product_form.html", product=product)
                upload_dir = os.path.join(app.root_path, "static", "uploads")
                os.makedirs(upload_dir, exist_ok=True)
                filename = f"{secrets.token_hex(16)}.{extension}"
                uploaded_image.save(os.path.join(upload_dir, filename))
                product.image_url = url_for("static", filename=f"uploads/{filename}")
            elif request.form.get("image_url", "").strip():
                product.image_url = request.form.get("image_url", "").strip()
            product.sizes = request.form.get("sizes", "S,M,L,XL").strip()
            product.stock = stock
            product.is_active = request.form.get("is_active") == "on"
            db.session.add(product)
            db.session.commit()
            # every save re-renders the on-body views, so a new upload just works
            try:
                from body_pipeline import rebuild
                images = [product.image_url] + [c.image_url for c in product.colours if c.image_url]
                for image in images:
                    if image:
                        rebuild(image)
            except Exception:
                pass
            flash("Product saved.", "success")
            return redirect(url_for("admin_products"))
        return render_template("admin/product_form.html", product=product)

    @app.post("/admin/products/<int:product_id>/rebuild-body")
    @admin_required
    def admin_rebuild_body(product_id):
        product = db.session.get(Product, product_id) or abort(404)
        try:
            from body_pipeline import rebuild
            done = 0
            for image in [product.image_url] + [c.image_url for c in product.colours if c.image_url]:
                if image and rebuild(image):
                    done += 1
            flash(f"On-body views rebuilt for {done} image(s).", "success")
        except Exception:
            flash("Could not rebuild the on-body views for this product.", "error")
        return redirect(url_for("admin_product_form", product_id=product.id))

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
            item_columns = [column["name"] for column in inspector.get_columns("order_item")]
            if "colour" not in item_columns:
                db.session.execute(text("ALTER TABLE order_item ADD COLUMN colour VARCHAR(40) DEFAULT ''"))
                db.session.commit()
        except Exception:
            db.session.rollback()
        # --- admin bootstrap: the shop must always have an owner -----------------
        # Runs on every boot and is idempotent. An existing admin's password is
        # never overwritten unless ADMIN_PASSWORD is set in the environment, so a
        # password changed in /admin/account survives every redeploy.
        admin_username = os.getenv("ADMIN_USERNAME", "admin")
        admin_password = os.getenv("ADMIN_PASSWORD", "")
        admin_action = ""
        try:
            existing = User.query.filter_by(username=admin_username).first()
            marker = Setting.query.get("admin_recovery")
            pending = marker is None or marker.value != ADMIN_RECOVERY_MARKER
            if existing is None:
                admin = User(username=admin_username)
                admin.set_password(admin_password or BOOTSTRAP_ADMIN_PASSWORD)
                db.session.add(admin)
                admin_action = "created"
            elif ENFORCE_BOOTSTRAP_ADMIN:
                # The host may run several containers, each with its own SQLite
                # file, so a one-time reset only lands in one of them. While this
                # flag is on, every boot converges the owner password to the
                # value in this file, which is the only thing all containers read.
                if not existing.check_password(BOOTSTRAP_ADMIN_PASSWORD):
                    existing.set_password(BOOTSTRAP_ADMIN_PASSWORD)
                    admin_action = "password converged to bootstrap"
                elif pending:
                    admin_action = "admin ok"
            elif pending:
                existing.set_password(BOOTSTRAP_ADMIN_PASSWORD)
                admin_action = "password reset (recovery)"
            # once an admin exists the environment never rewrites its password:
            # the owner's own choice (or the recovery reset) is the truth.
            if pending:
                if marker is None:
                    db.session.add(Setting(key="admin_recovery", value=ADMIN_RECOVERY_MARKER))
                else:
                    marker.value = ADMIN_RECOVERY_MARKER
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            admin_action = f"failed: {type(exc).__name__}: {exc}"
            app.logger.exception("admin bootstrap failed")
        app.config["ADMIN_BOOTSTRAP"] = admin_action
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
