import os
from app import create_app, db, Product, ProductColour
from catalogue import PRODUCTS
app = create_app()
with app.app_context():
    for i, e in enumerate(PRODUCTS):
        p = Product.query.filter_by(slug=e["slug"]).first()
        if not p:
            p = Product(slug=e["slug"]); db.session.add(p); db.session.flush()
        p.name, p.category, p.price = e["name"], e["category"], e["price"]
        p.description, p.sizes, p.stock = e["description"], e["sizes"], e["stock"]
        p.image_url, p.is_active = e["image"], True
        ProductColour.query.filter_by(product_id=p.id).delete()
        for j, c in enumerate(e["colours"]):
            db.session.add(ProductColour(product_id=p.id, name=c["name"], hex=c["hex"],
                                         image_url=c["image"], stock=c["stock"], position=j))
    db.session.commit()
    print("products", Product.query.count(), "colours", ProductColour.query.count())
