"""All tests use temporary local stores."""
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
import db
import recovery
from app import app

HEADERS = {"X-StockFlow": "1"}
OWNER = dict(name="Test Owner", email="owner@example.org", password="test-password-123", shop="Test store")
ITEM = dict(name="Mouse", category="Accessories", sku="M1", cost=30000, price=50000, stock=5, minimum=2)


class ShopTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(db, "FILE", Path(folder) / "test.db"))
        self.enterContext(patch.object(db, "URL", None))
        self.enterContext(patch.dict(os.environ, {"SETUP_KEY": "", "VERCEL": "", "COOKIE_SECURE": "", "STOCKFLOW_SMTP": ""}))
        self.client = self.enterContext(TestClient(app, headers=HEADERS))

    def post(self, path, payload=None, code=200):
        result = self.client.post("/api/" + path, json=payload or {})
        self.assertEqual(result.status_code, code, result.text)
        return result.json()

    def store(self):
        return self.client.get("/api/store").json()

    def setup_store(self):
        self.post("setup", OWNER)
        self.post("products", ITEM)

    def sale(self, qty):
        return dict(ref=str(uuid4()), items=[dict(product=1, qty=qty)])

    def test_product_codes(self):
        self.post("setup", OWNER)
        item = ITEM.copy()
        del item["sku"]
        preview = self.client.get("/api/products/next-codes").json()
        self.assertEqual(preview, {"sku": "SF-1001", "barcode": "0400000010014"})
        first = self.post("products", item)
        self.assertEqual(first, dict(preview, id=1))
        self.assertEqual(self.post("products?pid=1", dict(item, name="USB mouse")), first)
        second = self.post("products", dict(item, sku=" ", barcode="001234567890"))
        self.assertEqual(second["barcode"], "001234567890")
        self.assertEqual(second["sku"], "SF-1002")
        self.post("products", dict(item, barcode=first["barcode"]), 409)
        self.post("products", dict(item, sku=second["barcode"]), 409)
        self.post("products", dict(item, sku="sf-1004", stock=0))
        self.post("products/3/archive")
        self.assertEqual(self.post("products", item)["sku"], "SF-1005")
        self.assertEqual(self.store()["products"][0]["barcode"] is not None, True)

    def test_concurrent_product_codes(self):
        self.post("setup", OWNER)
        with ThreadPoolExecutor(3) as pool:
            rows = list(pool.map(lambda i: self.post("products", dict(ITEM, sku="", barcode="")), range(3)))
        self.assertEqual(len({row["barcode"] for row in rows}), 3)
        self.assertEqual(len({row["sku"] for row in rows}), 3)

    def test_sale_and_cancel(self):
        self.setup_store()
        sale = dict(self.sale(2), discount=10000, tax_rate=18)
        self.post("orders", sale)
        self.post("orders", sale)
        record = self.store()
        self.assertEqual(len(record["orders"]), 1)
        self.assertEqual(record["products"][0]["stock"], 3)
        self.assertEqual(record["orders"][0]["profit"], 30000)
        self.assertEqual(record["orders"][0]["total"], 106200)
        self.post("products?pid=1", dict(ITEM, price=99999))
        invoice = self.client.get("/api/orders/1").json()
        self.assertEqual(invoice["items"][0]["price"], 50000)
        self.post("orders/1/cancel")
        self.post("orders/1/cancel", code=409)
        self.assertEqual(self.store()["products"][0]["stock"], 5)
        self.assertEqual(self.store()["top"], [])

    def test_employee_access(self):
        self.setup_store()
        account = dict(OWNER, name="Staff", email="employee@example.org")
        self.post("team", account)
        self.post("orders", self.sale(1))
        staff = TestClient(app, headers=HEADERS)
        self.assertEqual(staff.post("/api/login", json=account).status_code, 200)
        result = staff.get("/api/store").json()
        self.assertNotIn("cost", result["products"][0])
        self.assertFalse(result["orders"])
        self.assertEqual(staff.get("/api/orders/1").status_code, 404)
        self.assertEqual(staff.post("/api/products", json=ITEM).status_code, 403)
        self.assertEqual(staff.post("/api/orders", json=self.sale(1)).status_code, 200)
        self.post("team/2/toggle")
        self.assertEqual(staff.get("/api/store").status_code, 401)
        self.post("logout")
        self.assertEqual(self.client.get("/api/store").status_code, 401)

    def test_stock_history_and_archive(self):
        self.setup_store()
        self.post("stock/1", dict(qty=-6, reason="Return"), 409)
        self.post("stock/1", dict(qty=2, reason="Restock"))
        self.post("orders", self.sale(7))
        self.post("products/1/archive")
        self.assertFalse(self.store()["products"])
        self.post("orders/1/cancel")
        self.assertEqual(self.store()["moves"][0]["balance"], 7)

    def test_concurrent_checkout(self):
        self.setup_store()
        def buy(_):
            return self.client.post("/api/orders", json=self.sale(4)).status_code
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(buy, range(2))), [200, 409])
        self.assertEqual(self.store()["products"][0]["stock"], 1)

    def test_invalid_cart(self):
        self.setup_store()
        self.post("products", dict(ITEM,sku="M2",stock=1))
        self.post("products", ITEM, 409)
        order = self.sale(3)
        order["items"].append(dict(product=2,qty=2))
        self.post("orders", order, 409)
        self.post("orders", dict(self.sale(1),discount=60000), 400)
        self.assertEqual(sum(p["stock"] for p in self.store()["products"]),6)
        self.assertFalse(self.store()["orders"])

    def test_demo(self):
        self.assertEqual(self.client.get("/").status_code,200)
        self.post("setup", dict(OWNER, sample=True))
        self.post("setup", OWNER, 409)
        result = self.store()
        self.assertEqual(len(result["products"]),12)
        self.assertGreater(len(result["orders"]),100)
        self.assertEqual(len(result["top"]),5)
        self.assertEqual(self.client.get("/static/app.js").status_code,200)

    def test_store_isolation(self):
        self.setup_store()
        self.post("team", dict(OWNER, email="staff@example.org"))
        self.post("contacts", dict(kind="customer",name="Private"))
        self.post("contacts", dict(kind="supplier",name="Restricted"))
        self.post("orders", self.sale(1))
        before = self.store()
        other = TestClient(app, headers=HEADERS)
        self.assertEqual(other.post("/api/signup",json=dict(OWNER,email="other@example.org")).status_code,200)
        snapshot = other.get("/api/store").json()
        for field in ("orders","products","contacts","moves","top"):
            self.assertEqual(snapshot[field], [])
        self.assertEqual(len(snapshot["logs"]), 1)
        self.assertEqual(len(snapshot["team"]), 1)
        self.assertEqual(other.get("/api/orders/1").status_code,404)
        for path,payload in [
            ("products?pid=1",dict(ITEM,sku="EDITED")), ("stock/1",dict(qty=1,reason="Test")),
            ("products/1/archive",{}), ("orders/1/cancel",{}), ("team/2/toggle",{}),
            ("orders",self.sale(1)), ("products",dict(ITEM,supplier=2)),
        ]:
            self.assertIn(other.post("/api/"+path,json=payload).status_code,(400,404,409),path)
        self.assertEqual(other.post("/api/products",json=ITEM).status_code,200)
        sale = self.sale(1)
        sale["items"][0]["product"] = 2
        self.assertEqual(other.post("/api/orders",json=dict(sale,customer=1)).status_code,400)
        self.assertEqual(other.post("/api/orders",json=sale).status_code,200)
        self.assertEqual(self.store(),before)
        self.assertEqual(self.client.get("/api/orders/2").status_code,404)

    def test_auth_pages(self):
        self.setup_store()
        for path in ("/signup","/login","/forgot-password","/reset-password"):
            self.assertEqual(self.client.get(path).status_code,200)
        self.post("signup",dict(OWNER,email=OWNER["email"].upper()),409)
        self.post("signup",dict(OWNER,email="demo@example.org",sample=True))
        self.assertEqual(len(self.store()["products"]),12)
        self.post("login",OWNER)
        self.assertEqual(len(self.store()["products"]),1)

    def test_password_reset(self):
        self.setup_store()
        email = OWNER["email"]
        self.assertEqual(self.post("forgot-password",dict(email=email)),
                         self.post("forgot-password",dict(email="nobody@example.org")))
        code = recovery.issue(email)
        payload = dict(email=email,code=code,password="updated-fixture-password")
        self.post("reset-password",dict(payload,code="invalid"),400)
        with db.connect(True) as conn:
            conn.run("UPDATE password_resets SET expires=0")
        self.post("reset-password",payload,400)
        payload["code"]=recovery.issue(email)
        self.post("reset-password",payload)
        self.post("reset-password",payload,400)
        self.assertEqual(self.client.get("/api/store").status_code,401)
        self.post("login",OWNER,401)
        self.post("login",payload)
        self.assertEqual(len(self.store()["products"]),1)

    def test_email_recovery(self):
        self.setup_store()
        with patch.dict(os.environ,{"STOCKFLOW_SMTP":"example.org", "STOCKFLOW_SENDER":"store@example.org",
                                    "STOCKFLOW_SMTP_PASSWORD":"test"}), patch("recovery.smtplib.SMTP_SSL") as smtp:
            for _ in range(2):
                self.post("forgot-password",dict(email=OWNER["email"]))
            send = smtp.return_value.__enter__.return_value.send_message
            send.assert_called_once()
            self.assertEqual(send.call_args.args[0]["To"],OWNER["email"])
            code = send.call_args.args[0].get_content().splitlines()[2]
            self.post("reset-password",dict(email=OWNER["email"],code=code,password="new-test-password"))
