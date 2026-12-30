"""All operations in a sale use the caller's single database transaction."""
from fastapi import HTTPException
from pydantic import BaseModel, Field
from uuid import UUID
from db import now, URL


def require(condition, error, code=400):
    if not condition:
        raise HTTPException(code, error)


class Line(BaseModel):
    product: int = Field(gt=0, le=2147483647)
    qty: int = Field(gt=0, le=100000)


class Sale(BaseModel):
    ref: UUID
    customer: int | None = Field(default=None, gt=0, le=2147483647)
    items: list[Line] = Field(min_length=1, max_length=100)
    discount: int = Field(default=0, ge=0, le=10**15)
    tax_rate: int = Field(default=0, ge=0, le=100)


def move(db, actor, product, delta, reason, at=None):
    row = db.one("""UPDATE products SET stock=stock+?
        WHERE id=? AND store_id=? AND active=1 AND stock+? BETWEEN 0 AND 100000000
        RETURNING stock""", (delta, product, db.store_id, delta))
    require(row, "Insufficient stock, archived item or stock limit exceeded. Refresh and retry.", 409)
    db.add("movements", product=product, actor=actor, change_qty=delta,
           balance=row["stock"], reason=reason, created=at or str(now()))


def create_sale(db, actor, order, at=None):
    at = at or str(now())
    ref = str(order.ref)
    if URL:
        db.run("SELECT pg_advisory_xact_lock(hashtext(?))", (ref,))
    old = db.one("SELECT id,employee FROM orders WHERE ref=? AND store_id=?", (ref,db.store_id))
    if old:
        require(old["employee"] == actor, "Order reference in use.", 409)
        return old["id"]

    buyer = "Walk-in customer"
    if order.customer:
        contact = db.one("SELECT name FROM contacts WHERE id=? AND store_id=? AND kind='customer'", (order.customer,db.store_id))
        require(contact, "Choose an existing customer.")
        buyer = contact["name"]

    subtotal = cost = 0
    lines = []
    require(len({line.product for line in order.items}) == len(order.items), "Duplicate item.")
    # Lock products in a stable order to avoid deadlocks on overlapping baskets.
    for line in sorted(order.items, key=lambda i: i.product):
        sql = "SELECT id,name,sku,price,cost,stock FROM products WHERE id=? AND store_id=? AND active=1"
        product = db.one(sql + (" FOR UPDATE" if URL else ""), (line.product,db.store_id))
        require(product, "This product is no longer available.", 409)
        require(product["stock"] >= line.qty, f"Only {product['stock']} left for {product['name']}.", 409)
        subtotal += product["price"] * line.qty
        cost += product["cost"] * line.qty
        lines.append((product, line.qty))

    net = subtotal - order.discount
    require(net >= 0, "Discount exceeds the subtotal.")
    tax = (net * order.tax_rate + 50) // 100
    sale = db.add("orders", ref=ref, employee=actor, customer=order.customer, buyer=buyer,
                  created=at, subtotal=subtotal, discount=order.discount, tax_rate=order.tax_rate,
                  tax=tax, total=net + tax, profit=net - cost)
    for p, qty in lines:
        db.add("items", sale=sale, product=p["id"], name=p["name"], sku=p["sku"],
               price=p["price"], cost=p["cost"], qty=qty)
        move(db, actor, p["id"], -qty, f"Sale #{sale}", at)
    db.log(actor, "Sale completed", f"Order #{sale}")
    return sale


def cancel(db, actor, sale):
    changed = db.run("UPDATE orders SET status='Cancelled' WHERE id=? AND store_id=? AND status='Completed'", (sale,db.store_id))
    require(changed.rowcount == 1, "Order missing or already cancelled.", 409)
    for item in db.all("SELECT * FROM items WHERE sale=? ORDER BY product", (sale,)):
        db.run("UPDATE products SET active=1 WHERE id=? AND store_id=?", (item["product"],db.store_id))
        move(db, actor, item["product"], item["qty"], f"Cancelled #{sale}")
    db.log(actor, "Order cancelled", f"Order #{sale}. Stock restored.")
