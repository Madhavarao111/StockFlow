"""StockFlow HTTP API. Run python app.py locally."""
import base64
import hashlib
import io
import os
import secrets
import time
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Depends, Request, Response, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field, ConfigDict
from werkzeug.security import generate_password_hash, check_password_hash

import db
from alerts import alert_owner
from recovery import Email, mail_enabled, router as recovery_router
from sales import Sale, create_sale, cancel, move, require


@asynccontextmanager
async def lifespan(app):
    db.initialize()
    yield


app = FastAPI(title="StockFlow", lifespan=lifespan)
app.include_router(recovery_router)
app.mount("/static", StaticFiles(directory=db.ROOT / "static"), name="static")


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method == "POST":
        if request.headers.get("x-stockflow") != "1":
            return JSONResponse({"detail": "Missing request header."}, 403)
        if int(request.headers.get("content-length", "0") or 0) > 1600000:
            return JSONResponse({"detail": "File too large."}, 413)
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(db.CONFLICT[0])
async def duplicate(request, exc):
    return JSONResponse({"detail": "That email, SKU, barcode or store already exists."}, 409)


for error in db.CONFLICT[1:]:
    app.add_exception_handler(error, duplicate)


@app.get("/")
@app.get("/login")
@app.get("/signup")
@app.get("/forgot-password")
@app.get("/reset-password")
def home():
    return FileResponse(db.ROOT / "static" / "index.html")


def token(request):
    return hashlib.sha256(request.cookies.get("sf", "").encode()).hexdigest()


def user(request: Request):
    with db.connect() as conn:
        row = conn.one("""SELECT u.id,u.name,u.role,u.email,u.store_id FROM users u JOIN sessions s ON u.id=s.user_id
            WHERE token=? AND expires>? AND active=1""", (token(request), int(time.time())))
        require(row, "Please sign in again.", 401)
        return row


def admin(person=Depends(user)):
    require(person["role"] == "admin", "Owner access required.", 403)
    return person


class Credentials(Email):
    password: str = Field(min_length=10, max_length=128)


class Account(Credentials):
    name: str = Field(min_length=1, max_length=65)


class Setup(Account):
    shop: str = Field(min_length=1, max_length=70)
    sample: bool = False
    key: str = ""


def session(conn, response, uid):
    raw = secrets.token_urlsafe(32)
    conn.run("DELETE FROM sessions WHERE expires<=?", (int(time.time()),))
    conn.run("INSERT INTO sessions VALUES(?,?,?)",
             (hashlib.sha256(raw.encode()).hexdigest(), uid, int(time.time()) + 43200))
    response.set_cookie("sf", raw, httponly=True, samesite="lax", max_age=43200,
                        secure=bool(os.getenv("VERCEL") or os.getenv("COOKIE_SECURE") == "1"))
    return {"ok": True}


@app.get("/api/status")
def status():
    with db.connect() as conn:
        return {"setup": not conn.one("SELECT id FROM users LIMIT 1"),
                "key": bool(os.getenv("SETUP_KEY")),
                "email_reset": mail_enabled(),
                "offline_reset": not db.URL and not os.getenv("VERCEL")}


@app.post("/api/setup")
@app.post("/api/signup")
def setup(body: Setup, request: Request, response: Response):
    key = os.getenv("SETUP_KEY")
    if key:
        require(secrets.compare_digest(body.key.encode(), key.encode()), "Incorrect setup key.", 403)
    require(body.name.strip() and body.shop.strip(), "Enter your name and store.")
    with db.connect(True) as conn:
        if request.url.path == "/api/setup":
            require(not conn.one("SELECT id FROM users LIMIT 1"), "Use Sign up for another store.", 409)
        conn.store_id = conn.add("stores", name=body.shop.strip())
        uid = conn.add("users", name=body.name.strip(), role="admin",
                       email=body.email.lower(), password=generate_password_hash(body.password))
        if body.sample:
            from sample import seed
            seed(conn, uid)
        conn.log(uid, "Store opened", body.shop)
        return session(conn, response, uid)


@app.post("/api/login")
def login(body: Credentials, response: Response):
    with db.connect(True) as conn:
        sql = "SELECT * FROM users WHERE email=? AND active=1"
        row = conn.one(sql + (" FOR UPDATE" if db.URL else ""), (body.email.lower(),))
        require(row and check_password_hash(row["password"], body.password), "Invalid sign-in details.", 401)
        return session(conn, response, row["id"])


@app.post("/api/logout")
def logout(request: Request, response: Response):
    with db.connect(True) as conn:
        conn.run("DELETE FROM sessions WHERE token=?", (token(request),))
    response.delete_cookie("sf")
    return {"ok": True}


@app.post("/api/team")
def add_employee(body: Account, owner=Depends(admin)):
    require(body.name.strip(), "Enter a name.")
    with db.connect(True, owner["store_id"]) as conn:
        uid = conn.add("users", name=body.name.strip(), email=body.email.lower(), role="employee",
                       password=generate_password_hash(body.password))
        conn.log(owner["id"], "Employee added", body.name)
        return {"id": uid}


@app.post("/api/team/{uid}/toggle")
def toggle(uid: int, owner=Depends(admin)):
    with db.connect(True, owner["store_id"]) as conn:
        row = conn.one("UPDATE users SET active=1-active WHERE id=? AND store_id=? AND role='employee' RETURNING name,active", (uid, conn.store_id))
        require(row, "Employee not found.", 404)
        conn.run("DELETE FROM sessions WHERE user_id=?", (uid,))
        conn.run("DELETE FROM password_resets WHERE user_id=?", (uid,))
        conn.log(owner["id"], "Employee enabled" if row["active"] else "Employee disabled", row["name"])
        return row


class Contact(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    kind: Literal["supplier", "customer"]
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(default="", max_length=150)
    phone: str = Field(default="", max_length=25)


@app.post("/api/contacts")
def contact(body: Contact, person=Depends(user)):
    require(person["role"] == "admin" or body.kind == "customer", "Owner access required.", 403)
    with db.connect(True, person["store_id"]) as conn:
        uid = conn.add("contacts", **body.model_dump())
        conn.log(person["id"], "Added " + body.kind, body.name)
        return {"id": uid}


class Product(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=90)
    sku: str = Field(default="", max_length=36)
    category: str = Field(min_length=1, max_length=50)
    barcode: str = Field(default="", max_length=60)
    supplier: int | None = None
    cost: int = Field(ge=0, le=100000000)
    price: int = Field(gt=0, le=100000000)
    minimum: int = Field(ge=0, le=1000000)
    stock: int = Field(default=0, ge=0, le=1000000)
    image: str | None = Field(default=None, max_length=1450000)


def thumbnail(encoded):
    try:
        data = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as pic:
            if pic.width * pic.height > 16000000:
                raise ValueError
            pic.thumbnail((180, 180))
            out = io.BytesIO()
            pic.convert("RGB").save(out, "JPEG", quality=85)
            return base64.b64encode(out.getvalue()).decode()
    except Exception:
        require(False, "Choose a valid PNG, JPG or WebP image up to 1 MB and 16 megapixels.")


@app.get("/api/images/{pid}")
def image(pid: int, person=Depends(user)):
    with db.connect(store_id=person["store_id"]) as conn:
        row = conn.one("SELECT image FROM products WHERE id=? AND store_id=?", (pid, conn.store_id))
        require(row and row["image"], "No image.", 404)
        return Response(base64.b64decode(row["image"]), media_type="image/jpeg")


def internal_barcode(number):
    """13 digits for in-store use, including the EAN check digit."""
    digits = f"04{number:010d}"
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(digits))
    return digits + str(-total % 10)


def code_taken(conn, code, exclude_id=0):
    # Checkout accepts either code, including codes on archived products
    # that must stay reserved for their original labels.
    return conn.one("""SELECT id FROM products WHERE store_id=? AND id<>?
        AND (sku=? OR UPPER(barcode)=?) LIMIT 1""",
        (conn.store_id, exclude_id, code.upper(), code.upper()))


def next_codes(conn, sku="", barcode=""):
    for code in (sku, barcode):
        if code:
            require(not code_taken(conn, code), "This SKU or barcode is already in use.", 409)
    count = conn.one("SELECT COUNT(*) AS n FROM products WHERE store_id=?", (conn.store_id,))
    number = 1001 + count["n"]
    while True:
        candidate = sku or f"SF-{number}"
        label = barcode or internal_barcode(number)
        if ((not sku and code_taken(conn, candidate)) or
                (not barcode and code_taken(conn, label)) or
                (not (sku and barcode) and candidate == label.upper())):
            number += 1
            continue
        return {"sku": candidate, "barcode": label}


@app.get("/api/products/next-codes")
def preview_codes(owner=Depends(admin)):
    # The preview reserves nothing. Recheck when the product is saved.
    with db.connect(store_id=owner["store_id"]) as conn:
        return next_codes(conn)


@app.post("/api/products")
def product(body: Product, pid: int | None = None, owner=Depends(admin)):
    values = body.model_dump(exclude={"stock", "image"})
    values.update(sku=body.sku.upper(), barcode=body.barcode or None)
    if body.image is not None:
        values["image"] = thumbnail(body.image) if body.image else None
    with db.connect(True, owner["store_id"]) as conn:
        # SQLite starts a write transaction with BEGIN IMMEDIATE. On Postgres
        # serialize code allocation for this store only.
        if db.URL:
            conn.one("SELECT id FROM stores WHERE id=? FOR UPDATE", (conn.store_id,))
        if body.supplier is not None:
            require(conn.one("SELECT id FROM contacts WHERE id=? AND store_id=? AND kind='supplier'", (body.supplier, conn.store_id)),
                    "Unknown supplier.")
        if pid is None:
            values.update(next_codes(conn, values["sku"], body.barcode))
            pid = conn.add("products", stock=0, **values)
            if body.stock:
                move(conn, owner["id"], pid, body.stock, "Opening stock")
            action = "Product created"
        else:
            current = conn.one("SELECT sku,barcode FROM products WHERE id=? AND store_id=? AND active=1",
                               (pid, conn.store_id))
            require(current, "Product not found.", 404)
            if not body.sku:
                values["sku"] = current["sku"]
            if "barcode" not in body.model_fields_set:
                values["barcode"] = current["barcode"]
            for key in ("sku", "barcode"):
                if values[key] and values[key] != current[key]:
                    require(not code_taken(conn, values[key], pid), "This SKU or barcode is already in use.", 409)
            fields = ",".join(k + "=?" for k in values)
            updated = conn.run(f"UPDATE products SET {fields} WHERE id=? AND store_id=? AND active=1",
                               (*values.values(), pid, conn.store_id))
            require(updated.rowcount, "Product not found.", 404)
            action = "Product edited"
        conn.log(owner["id"], action, body.name)
        return {"id": pid, "sku": values["sku"], "barcode": values["barcode"]}


@app.post("/api/products/{pid}/archive")
def archive(pid: int, owner=Depends(admin)):
    with db.connect(True, owner["store_id"]) as conn:
        row = conn.one("UPDATE products SET active=0 WHERE id=? AND store_id=? AND active=1 AND stock=0 RETURNING name", (pid, conn.store_id))
        require(row, "Only empty products can be archived.", 409)
        conn.log(owner["id"], "Product archived", row["name"])
        return row


class Adjustment(BaseModel):
    qty: int = Field(ge=-1000000, le=1000000)
    reason: str = Field(min_length=1, max_length=100)


@app.post("/api/stock/{pid}")
def stock(pid: int, body: Adjustment, tasks: BackgroundTasks, owner=Depends(admin)):
    require(body.qty and body.reason.strip(), "Enter a nonzero change and a reason.")
    with db.connect(True, owner["store_id"]) as conn:
        move(conn, owner["id"], pid, body.qty, body.reason)
        conn.log(owner["id"], "Stock adjusted", f"Product #{pid} · {body.qty:+} · {body.reason}")
    if body.qty < 0:
        tasks.add_task(alert_owner, owner["store_id"], [pid])
    return {"ok": True}


@app.post("/api/orders")
def order(body: Sale, tasks: BackgroundTasks, person=Depends(user)):
    with db.connect(True, person["store_id"]) as conn:
        previous = conn.one("SELECT id FROM orders WHERE ref=? AND store_id=?", (str(body.ref),conn.store_id))
        sale = create_sale(conn, person["id"], body)
    if not previous:
        tasks.add_task(alert_owner, person["store_id"], [item.product for item in body.items])
    return {"id": sale}


@app.post("/api/orders/{sale}/cancel")
def reverse(sale: int, owner=Depends(admin)):
    with db.connect(True, owner["store_id"]) as conn:
        cancel(conn, owner["id"], sale)
        return {"ok": True}


@app.get("/api/orders/{sale}")
def invoice(sale: int, person=Depends(user)):
    with db.connect() as conn:
        row = conn.one("SELECT * FROM orders WHERE id=? AND store_id=?", (sale,person["store_id"]))
        require(row and (person["role"] == "admin" or row["employee"] == person["id"]), "Order not found.", 404)
        row.pop("profit")
        row.pop("ref")
        row["items"] = conn.all("SELECT sku,name,qty,price FROM items WHERE sale=? ORDER BY id", (sale,))
        return row


@app.get("/api/store")
def store(person=Depends(user)):
    owner = person["role"] == "admin"
    sid = person["store_id"]
    with db.connect() as conn:
        products = conn.all("""SELECT id,sku,barcode,category,name,price,stock,minimum,
            CASE WHEN image IS NULL THEN 0 ELSE 1 END AS photo""" +
            (",cost,supplier" if owner else "") + " FROM products WHERE store_id=? AND active=1 ORDER BY name", (sid,))
        orders = conn.all("""SELECT o.id,o.buyer,o.created,o.status,o.total,o.discount,o.tax,
            u.name AS seller""" + (",o.profit" if owner else "") +
            " FROM orders o JOIN users u ON u.id=o.employee WHERE o.store_id=?" +
            ("" if owner else " AND o.employee=?") + " ORDER BY o.id DESC", (sid,) if owner else (sid,person["id"]))
        result = dict(user=person, shop=conn.one("SELECT name FROM stores WHERE id=?", (sid,))["name"],
                      today=str(db.now().date()), products=products, orders=orders,
                      contacts=conn.all("SELECT * FROM contacts WHERE store_id=?" + ("" if owner else " AND kind='customer'") +
                                        " ORDER BY name", (sid,)))
        if owner:
            result["team"] = conn.all("SELECT id,name,email,role,active FROM users WHERE store_id=? ORDER BY id", (sid,))
            result["logs"] = conn.all("""SELECT a.*,u.name FROM activity a JOIN users u ON u.id=a.actor
                WHERE u.store_id=? ORDER BY a.id DESC LIMIT 500""", (sid,))
            result["moves"] = conn.all("""SELECT m.*,p.name,p.sku,u.name AS staff FROM movements m
                JOIN products p ON p.id=m.product JOIN users u ON u.id=m.actor WHERE p.store_id=? ORDER BY m.id DESC LIMIT 1000""", (sid,))
            result["top"] = conn.all("""SELECT p.id,p.name,p.category,SUM(i.qty) AS units FROM items i
                JOIN orders o ON o.id=i.sale JOIN products p ON p.id=i.product WHERE o.status='Completed'
                AND o.store_id=? AND p.store_id=? GROUP BY p.id,p.name,p.category ORDER BY units DESC,p.name LIMIT 5""", (sid,sid))
        return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PORT", "8016")))
