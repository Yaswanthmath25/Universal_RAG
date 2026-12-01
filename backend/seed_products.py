"""
Seed sample products into the database.
Run once:  python -m backend.seed_products
"""

from decimal import Decimal

from backend.database import SessionLocal
from backend.models import Product


PRODUCTS = [
    # name, sku, price, stock, description
    ("iPhone 16", "SKU-ELE-200", "72000", 9, "Apple iPhone 16, 128GB"),
    ("Samsung Galaxy S25", "SKU-ELE-201", "78000", 7, "Samsung flagship, 256GB"),
    ("OnePlus 13", "SKU-ELE-202", "69000", 11, "OnePlus flagship phone"),
    ("Redmi Note 14", "SKU-ELE-203", "18000", 20, "Budget smartphone"),
    ("Realme 14 Pro", "SKU-ELE-204", "25000", 12, "Mid-range phone"),
    ("Apple MacBook Air", "SKU-ELE-210", "95000", 4, "M2 chip, 8GB RAM, 256GB SSD"),
    ("Dell Laptop", "SKU-ELE-211", "55000", 8, "Dell Inspiron 15"),
    ("HP Laptop", "SKU-ELE-212", "48000", 14, "HP Pavilion 14"),
    ("Lenovo Laptop", "SKU-ELE-213", "52000", 7, "Lenovo IdeaPad"),
    ("Asus VivoBook", "SKU-ELE-214", "62000", 6, "Asus VivoBook 15"),
    ("boAt Airdopes 141", "SKU-AUD-300", "1299", 29, "TWS earbuds"),
    ("boAt Rockerz 450", "SKU-AUD-301", "1999", 24, "Bluetooth headphones"),
    ("Sony WH-CH520", "SKU-AUD-302", "4499", 13, "Wireless headphones"),
    ("Sony WF-C700N", "SKU-AUD-303", "7999", 10, "Noise cancelling earbuds"),
    ("Samsung Galaxy Buds FE", "SKU-AUD-304", "6999", 12, "Wireless earbuds"),
    ("OnePlus Buds 3", "SKU-AUD-305", "5499", 14, "TWS earbuds"),
    ("Logitech Wireless Mouse", "SKU-ACC-400", "899", 23, "Wireless mouse"),
    ("Samsung 25W Charger", "SKU-ACC-401", "1299", 19, "Fast charger"),
    ("Portronics USB-C Cable", "SKU-ACC-402", "399", 36, "USB-C to USB-C cable"),
]


def seed():
    db = SessionLocal()
    created = 0
    skipped = 0

    try:
        for name, sku, price, stock, desc in PRODUCTS:
            existing = db.query(Product).filter(Product.sku == sku).first()
            if existing:
                skipped += 1
                continue

            db.add(Product(
                name=name,
                sku=sku,
                price=Decimal(price),
                stock_quantity=stock,
                description=desc,
                is_active=True,
            ))
            created += 1

        db.commit()
        print(f"\n✅ Created {created} products, skipped {skipped} existing.")
    except Exception as error:
        db.rollback()
        print("❌ Seed failed:", error)
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()