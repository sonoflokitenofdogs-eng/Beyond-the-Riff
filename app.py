import os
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

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address, default_limits=[])


def database_uri():
    uri = os.getenv("DATABASE_URL", "sqlite:///beyond_the_riff.db")
    if uri.startswith("postgres://"):
        uri = uri.replace("postgres://", "postgresql://", 1)
    return uri


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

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


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(160), nullable=False)
    phone = db.Column(db.String(40), nullable=False)
    address = db.Column(db.Text, nullable=False)
    notes = db.Column(db.Text, default="")
    status = db.Column(db.String(30), default="new", nullable=False)
    total = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship("OrderItem", backref="order", cascade="all, delete-orphan", lazy=True)


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=True)
    product_name = db.Column(db.String(160), nullable=False)
    size = db.Column(db.String(20), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        return view(*args, **kwargs)
    return wrapped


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
    )
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "admin_login"
    login_manager.login_message = "Please sign in to access the admin area."
    csrf.init_app(app)
    limiter.init_app(app)
    login_manager.session_protection = "strong"

    @app.context_processor
    def inject_cart_count():
        cart = session.get("cart", {})
        return {"cart_count": sum(int(item.get("quantity", 0)) for item in cart.values()),
                "now_year": datetime.utcnow().year}

    @app.route("/")
    def index():
        products = Product.query.filter_by(is_active=True).order_by(Product.created_at.desc()).all()
        return render_template("index.html", products=products)

    @app.route("/product/<slug>")
    def product_detail(slug):
        product = Product.query.filter_by(slug=slug, is_active=True).first_or_404()
        return render_template("product.html", product=product)

    @app.post("/cart/add/<int:product_id>")
    def add_to_cart(product_id):
        product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
        size = request.form.get("size", "").strip().upper()
        quantity = max(1, min(int(request.form.get("quantity", 1) or 1), 10))
        allowed_sizes = [s.strip() for s in (product.sizes or "").split(",") if s.strip()]
        if size not in allowed_sizes:
            flash("Choose a valid size before adding this item.", "error")
            return redirect(request.referrer or url_for("index"))
        if product.stock < quantity:
            flash("Not enough stock available for this quantity.", "error")
            return redirect(request.referrer or url_for("index"))
        cart = session.get("cart", {})
        key = f"{product.id}:{size}"
        current_qty = int(cart.get(key, {}).get("quantity", 0))
        if current_qty + quantity > product.stock:
            flash("Your bag quantity exceeds available stock.", "error")
            return redirect(request.referrer or url_for("index"))
        cart[key] = {"product_id": product.id, "name": product.name, "price": str(product.price),
                     "size": size, "quantity": current_qty + quantity, "image_url": product.image_url or ""}
        session["cart"] = cart
        flash(f"{product.name} added to your bag.", "success")
        return redirect(request.referrer or url_for("index"))

    @app.route("/cart")
    def cart():
        cart_items = []
        subtotal = Decimal("0.00")
        for key, item in session.get("cart", {}).items():
            price = Decimal(str(item["price"]))
            qty = int(item["quantity"])
            subtotal += price * qty
            cart_items.append({**item, "key": key, "line_total": price * qty})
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
                    if not product or qty > product.stock:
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
            flash("Your bag is empty.", "error")
            return redirect(url_for("index"))
        lines, total = [], Decimal("0.00")
        for key, item in cart.items():
            product = db.session.get(Product, int(item["product_id"]))
            qty = int(item["quantity"])
            if not product or not product.is_active or qty > product.stock:
                flash(f"{item['name']} is no longer available in that quantity.", "error")
                return redirect(url_for("cart"))
            price = Decimal(str(product.price))
            total += price * qty
            lines.append((product, item["size"], qty, price))
        if request.method == "POST":
            name = request.form.get("customer_name", "").strip()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip()
            notes = request.form.get("notes", "").strip()
            if not name or not phone or not address:
                flash("Name, phone and delivery address are required.", "error")
                return render_template("checkout.html", total=total)
            order = Order(customer_name=name, phone=phone, address=address, notes=notes,
                          total=total, status="new")
            db.session.add(order)
            for product, size, qty, price in lines:
                product.stock -= qty
                db.session.add(OrderItem(order=order, product_id=product.id, product_name=product.name,
                                         size=size, quantity=qty, unit_price=price))
            db.session.commit()
            session["cart"] = {}
            return render_template("order_success.html", order=order)
        return render_template("checkout.html", total=total)

    @app.route("/about")
    def about():
        return render_template("about.html")

    @app.route("/contact")
    def contact():
        return render_template("contact.html")

    @app.route("/health")
    def health():
        try:
            db.session.execute(text("SELECT 1"))
            return {"status": "ok", "database": "connected"}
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
                login_user(user, remember=False, fresh=True)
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
            flash("Product saved.", "success")
            return redirect(url_for("admin_products"))
        return render_template("admin/product_form.html", product=product)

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
        admin_username = os.getenv("ADMIN_USERNAME", "admin")
        admin_password = os.getenv("ADMIN_PASSWORD", "")
        if admin_password and not User.query.filter_by(username=admin_username).first():
            admin = User(username=admin_username)
            admin.set_password(admin_password)
            db.session.add(admin)
            db.session.commit()
        if Product.query.count() == 0:
            seed = [
                ("Rebel Soul Tee", "rebel-soul-tee", "A statement graphic tee for the ones who never blend in.", "graphic", 650, "S,M,L,XL,XXL", 20),
                ("Crimson Ritual Tee", "crimson-ritual-tee", "Dark artwork. Heavy attitude. Everyday fit.", "graphic", 720, "S,M,L,XL,XXL", 15),
                ("Midnight Reign Tee", "midnight-reign-tee", "A clean dark classic for after-hours energy.", "dark", 590, "S,M,L,XL", 18),
                ("Iron Discipline Tee", "iron-discipline-tee", "Built for strength, sound and individuality.", "dark", 680, "S,M,L,XL,XXL", 12),
            ]
            for name, slug, desc, category, price, sizes, stock in seed:
                db.session.add(Product(name=name, slug=slug, description=desc, category=category,
                                       price=price, sizes=sizes, stock=stock, is_active=True))
            db.session.commit()
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=False)
