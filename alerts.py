"""Optional low-stock email, sent after the stock transaction commits."""
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

import db


def alert_owner(store_id, ids):
    host = os.getenv("STOCKFLOW_SMTP")
    if not host:
        return
    try:
        with db.connect() as conn:
            owner = conn.one("SELECT email FROM users WHERE role='admin' AND store_id=?", (store_id,))
            if not owner or owner["email"] != os.getenv("STOCKFLOW_RECIPIENT", "").lower():
                return
            rows = conn.all("SELECT name,stock FROM products WHERE store_id=? AND stock<=minimum AND id IN (" +
                            ",".join("?" for _ in ids) + ")", [store_id, *ids])
        if not rows:
            return
        message = EmailMessage()
        message["From"] = os.environ["STOCKFLOW_SENDER"]
        message["To"] = os.environ["STOCKFLOW_RECIPIENT"]
        message["Subject"] = "StockFlow | Low stock"
        message.set_content("\n".join(f"{p['name']} — {p['stock']} remaining" for p in rows))
        with smtplib.SMTP_SSL(host, 465, context=ssl.create_default_context(), timeout=8) as server:
            server.login(message["From"], os.environ["STOCKFLOW_SMTP_PASSWORD"])
            server.send_message(message)
    except Exception:
        logging.warning("Stock alert email failed. Check your SMTP configuration.")
