"""Optional example shop, created only when selected during setup."""
from datetime import timedelta
from uuid import uuid4
from random import Random
from db import now
from sales import move, create_sale, Sale


def seed(db, uid):
    rng = Random(18)
    people = [db.add("contacts", name=name, kind="customer") for name in
              ("Riya Sen", "Kiran Rao", "Meera Shah", "Arjun Kumar", "Priya Joshi", "Kabir Das")]
    supplier = db.add("contacts", name="Orbit Electronics", kind="supplier")
    products = [
        ("Wireless Mouse", "Accessories", 300, 500, 4),
        ("Studio Headphones", "Audio", 1500, 2250, 17),
        ("Mechanical Keyboard", "Accessories", 1100, 1599, 3),
        ("USB-C Hub", "Adapters", 650, 950, 0),
        ("Portable Speaker", "Audio", 900, 1350, 29),
        ("Laptop Stand", "Accessories", 450, 749, 8),
        ("HD Webcam", "Cameras", 1100, 1499, 5),
        ("Travel Charger", "Power", 700, 999, 22),
        ("USB-C Cable", "Adapters", 150, 299, 32),
        ("Power Bank", "Power", 899, 1299, 13),
        ("Desk Lamp", "Lighting", 400, 699, 21),
        ("Bluetooth Earbuds", "Audio", 1100, 1799, 14),
    ]
    ids = []
    for i, (name, category, cost, price, final) in enumerate(products):
        ids.append(db.add("products", name=name, sku=f"SF-{1001+i}", supplier=supplier,
                          category=category, cost=cost*100, price=price*100, stock=0, minimum=5))
    today = now()
    history = []
    counts = [4, 6, 3, 7, 5, 9, 7, 8, 3, 4, 6, 2, 7, 6, 8, 9, 6, 4, 5, 7, 3, 6, 5, 3, 6, 4, 8, 6, 9, 8]
    for day, count in enumerate(counts):
        for j in range(count):
            date = (today - timedelta(days=29-day)).replace(hour=0, minute=0, second=0)
            minutes = (today.hour*60 + today.minute if day == 29 else 1120)
            at = date + timedelta(minutes=minutes*(j+1)//count)
            pid = rng.choice(ids + ids[:5] + ids[:2])
            order = Sale(ref=uuid4(), customer=rng.choice(people),
                         items=[dict(product=pid, qty=rng.randint(1, 3))])
            history.append((str(at), order))
    for i, pid in enumerate(ids):
        sold = sum(order.items[0].qty for _, order in history if order.items[0].product == pid)
        move(db, uid, pid, sold + products[i][-1], "Opening stock", str(today - timedelta(days=30)))
    for at, sale in history:
        create_sale(db, uid, sale, at)
