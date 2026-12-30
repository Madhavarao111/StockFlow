# StockFlow

A multi-store inventory and billing app with a FastAPI backend and plain HTML, CSS and JavaScript. All charts are drawn locally using SVG.

## Run locally

This repository contains source code only. To run it on Windows, open PowerShell in the project folder and use Python 3.12.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe launch.py
```

Open the local address printed by the launcher. Use /signup to create a new store with a unique email and a password of at least ten characters. Use /login to access an existing account. Each owner has a separate store. Add employees from Team. Choose example records only for demo stores. Existing databases are migrated at startup. Back up before upgrading.

## Password recovery

Choose Forgot password on /login. For local SQLite without email, run Get reset code.bat on the computer hosting the database, enter the account email and paste the resulting code on /reset-password. Only allow trusted administrators access to this folder and the server. Anyone with database file access can control every store. Never share codes. For hosted stores configure STOCKFLOW_SMTP, STOCKFLOW_SENDER and STOCKFLOW_SMTP_PASSWORD to deliver codes by email. A new code replaces the old one, expires in 15 minutes and can be used once. Password resets sign out all sessions for the account.

## Tests and API reference

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

Tests run against temporary SQLite databases. The API reference is available at /docs. Writes require the X-StockFlow header with value 1 and authenticated routes use the session cookie.

## Try it
1. Add a supplier and a product. Leave SKU and barcode blank to generate both on save. You can also type a SKU or scan the package barcode. The preview can change if someone else saves first. Internal codes are for your store only. Open Edit to download the generated barcode as an SVG. Adjust stock with a reason to record a delivery or return. Archive empty products to preserve order history.
2. Create a customer and start a new order. Search by SKU or barcode, choose quantities and apply a fixed rupee discount and optional whole percentage GST on the discounted total.
3. Complete the sale, then use Print / Save PDF and choose Save as PDF. Receipts are for demonstration and do not implement statutory tax invoicing. Cancel a completed sale as owner to restore stock, including archived products.
4. Use Team to add an employee. Employees can see products, create customers, place orders and view their own receipts. Cost, profit, adjustments, suppliers and cancellations are owner-only.
5. Revenue excludes GST and cancelled orders. Gross profit subtracts the original unit cost. The store clock uses IST. CSV exports include all matching records across pages. History views load the last 1,000 movements and 500 activity entries.

## Data and configuration
Local data lives in stockflow.db. Stop the app before copying the database for backup. Keep the database, runtime folder and .env out of Git. Use a dedicated PostgreSQL database for online use. Never point StockFlow at ResumeAI's database. Set DATABASE_URL before launching to create tables there. Changing databases does not migrate local data. Use SETUP_KEY for remote setup and COOKIE_SECURE=1 behind HTTPS. This small-store version loads the catalog and accessible orders into the browser. Add rate limits, backups and server-side pagination before a large deployment.

Low-stock alerts work on the dashboard automatically. To enable optional email after stock decreases, set all four STOCKFLOW_ email variables in .env with an SMTP-over-TLS host on port 465, sender address, app password and recipient. Stock alerts are emailed only if the recipient matches the affected store owner's email. No email is sent by default. SETUP_KEY, if configured, restricts all new owner registrations.

## Code map
- app.py handles authentication, role checks, inventory and API endpoints.
- db.py and schema.sql manage database connections and tables.
- sales.py checks quantities and records sales, stock changes, discounts and cancellations in transactions.
- alerts.py handles optional email. sample.py builds the demo dataset.
- static contains the interface. test_stockflow.py tests temporary stores only.
