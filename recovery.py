"""Single-use reset codes. Run this file on the store host for offline recovery."""
import hashlib
import logging
import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from werkzeug.security import generate_password_hash

import db

router = APIRouter()


class Email(BaseModel):
    email: str = Field(max_length=150, pattern=r"^[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+$")


class Reset(Email):
    code: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=10, max_length=128)


def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


def mail_enabled():
    return all(os.getenv(name) for name in
               ("STOCKFLOW_SMTP", "STOCKFLOW_SENDER", "STOCKFLOW_SMTP_PASSWORD"))


def issue(email, throttle=False):
    now = int(time.time())
    with db.connect(True) as conn:
        sql = "SELECT id FROM users WHERE email=? AND active=1"
        row = conn.one(sql + (" FOR UPDATE" if db.URL else ""), (email.lower(),))
        if not row:
            return
        uid = row["id"]
        old = conn.one("SELECT issued FROM password_resets WHERE user_id=?", (uid,))
        if throttle and old and now-old["issued"] < 60:
            return
        code = secrets.token_urlsafe(18)
        conn.run("DELETE FROM password_resets WHERE user_id=?", (uid,))
        conn.run("INSERT INTO password_resets(user_id,digest,issued,expires) VALUES(?,?,?,?)",
                 (uid, digest(code), now, now+900))
        return code


def send_code(email):
    try:
        code = issue(email, throttle=True)
        if not code:
            return
        msg = EmailMessage()
        msg["From"] = os.environ["STOCKFLOW_SENDER"]
        msg["To"] = email
        msg["Subject"] = "StockFlow password reset"
        msg.set_content(f"Enter this code on StockFlow within 15 minutes:\n\n{code}\n\n"
                        "If you did not request this, ignore this message. Never share this code.")
        with smtplib.SMTP_SSL(os.environ["STOCKFLOW_SMTP"], 465,
                              context=ssl.create_default_context(), timeout=10) as server:
            server.login(msg["From"], os.environ["STOCKFLOW_SMTP_PASSWORD"])
            server.send_message(msg, to_addrs=[email])
    except Exception:
        logging.warning("Unable to deliver password reset email. Check SMTP settings.")


@router.post("/api/forgot-password")
def forgot(body: Email, tasks: BackgroundTasks):
    if mail_enabled():
        tasks.add_task(send_code, body.email.lower())
    return {"email_reset": mail_enabled()}


@router.post("/api/reset-password")
def reset(body: Reset):
    with db.connect(True) as conn:
        sql = "SELECT id FROM users WHERE email=? AND active=1"
        person = conn.one(sql + (" FOR UPDATE" if db.URL else ""), (body.email.lower(),))
        if not person or not conn.run("""DELETE FROM password_resets WHERE
                user_id=? AND digest=? AND expires>?""",
                (person["id"], digest(body.code.strip()), int(time.time()))).rowcount:
            raise HTTPException(400, "Invalid or expired code. Request another code.")
        uid = person["id"]
        conn.run("UPDATE users SET password=? WHERE id=?", (generate_password_hash(body.password), uid))
        conn.run("DELETE FROM sessions WHERE user_id=?", (uid,))
        conn.log(uid, "Password reset", "Signed out all sessions")
    return {"ok": True}


if __name__ == "__main__":
    if mail_enabled() or os.getenv("VERCEL") or db.URL:
        raise SystemExit("Use the email recovery option for a hosted store.")
    address = input("Enter your registered StockFlow email: ").strip()
    code = issue(address)
    print("One-time code (valid for 15 minutes): " + code if code else "No active account found.")
