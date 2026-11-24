# Amir Warehouse & Accounting (AmirHesab)

A simple, offline bookkeeping and inventory program for a phone-accessory shop:
**purchase invoices, automatic stock, sales, services, expenses, monthly profit and a cash box**.
The interface is Persian, dates are Jalali (Persian calendar) and money is in Toman.
It runs on **Windows 10 / 11** and needs no Python and no internet connection.

> **Persian documentation:** [README.fa.md](README.fa.md)

![Dashboard](docs/shot-1-dashboard.png)

---

## Contents

- [What it does](#what-it-does)
- [Install on Windows](#install-on-windows)
- [First run](#first-run)
- [Page guide](#page-guide)
- [Customers and suppliers](#customers-and-suppliers)
- [Cash box](#cash-box)
- [Right-to-left text and mixed Persian/English](#right-to-left-text-and-mixed-persianenglish)
- [Backup, restore and moving to a new computer](#backup-restore-and-moving-to-a-new-computer)
- [Logins, users and password recovery](#logins-users-and-password-recovery)
- [Updating](#updating)
- [Build from source](#build-from-source)
- [Tests](#tests)
- [Project structure](#project-structure)
- [Troubleshooting](#troubleshooting)

---

## What it does

| Need | Status |
|---|---|
| Purchase invoice that adds the product, quantity and cost to stock automatically | ✅ |
| Product suggestions while typing (`کالگی` → all bulbs, `25 وات` → all 25 W parts, `25W` == `25 وات`) | ✅ |
| Unknown product is created automatically from the purchase invoice | ✅ |
| Selling a product and reducing stock | ✅ |
| Choosing the **customer account** for a sales invoice by typing part of the name | ✅ |
| Partial payment on an invoice, remainder booked as customer debt | ✅ |
| **Discount** and **shipping cost** on a sales invoice | ✅ |
| One **received** box on the sales invoice: `0` = all credit, equal to the total = all cash, any amount reduces the customer account | ✅ |
| **Thousands separators while typing** prices (`3000` → `3,000`), everywhere money is entered | ✅ |
| Monthly profit for every Jalali month, plus net profit (goods + services − expenses) | ✅ |
| Purchase-price warning when the cost of an item changed since you bought it | ✅ |
| Services (income without goods) and expenses, with categories | ✅ |
| **Received amount on a service** — the unpaid remainder is added to the party's account | ✅ |
| **Sales and purchase returns**, with stock and profit corrected automatically | ✅ |
| **Cheque registry** with issue/due dates, bank, serial and cleared/bounced status | ✅ |
| **Debt reminders** — a ready message for WhatsApp, SMS or the clipboard, per customer | ✅ |
| **Daily and weekly profit chart**, with returns and expenses included | ✅ |
| **Invoice PDF**, 80 mm **thermal print**, and sending the invoice by **WhatsApp or SMS** | ✅ |
| **Custom auto-backup folder** with a Jalali date and 24-hour time in every filename | ✅ |
| **Startup and shutdown sounds** (generated locally, optional) | ✅ |
| **Phone view over the local network** (read-only sales dashboard, token protected) | ✅ |
| **Rounded 3D cards**, raised buttons and a scrollable, responsive layout | ✅ |
| Multiple warehouses, transfer between them, stock counting, reorder levels, FIFO or moving average | ✅ |
| Customers/suppliers with running balance, statement of account, CSV/print | ✅ |
| Cash box: receive from a customer (partial / full / extra credit), **pay to a customer**, pay a supplier, deposit, withdraw | ✅ |
| **Document number** for every receipt/payment, searchable in the cash box, with a **note** shown in the statement | ✅ |
| Edit or delete any cash-box row on the spot | ✅ |
| **Print an invoice with full details** (items, discount, shipping, paid, remainder) from the invoice history | ✅ |
| Statement of account shows the **items of every invoice**; the print walks invoice by invoice (number, date, items and prices), then receipts/payments with their document numbers | ✅ |
| Printed invoices and statements use **alternating row shading** instead of table borders, and end with item/خدمت/receipt/payment totals plus “X تومان بدهکار است / طلبکار است” | ✅ |
| Edit or delete invoices; stock and monthly profit are corrected automatically | ✅ |
| Automatic invoice numbering (`فروش-1405-0007`, `خرید-1405-0012`, …) | ✅ |
| Jalali date picker everywhere, Persian digits option | ✅ |
| Daily backups, manual backup/restore, CSV export, printing | ✅ |
| Optional numeric login PIN | ✅ |
| In-app updater (downloads and installs the new version from GitHub) | ✅ |

---

## Install on Windows

### Option 1 — download from GitHub (recommended)

Latest release: <https://github.com/amir12120/Warehouse/releases/latest>

1. Download **AmirHesab-Setup-…-win-x64.zip** from the Releases page.
2. Extract the **whole** zip to a folder (do not run anything from inside the zip).
3. Double-click **install.cmd**.

The installer prints its progress in English, so the text is readable in the
Windows command prompt. It installs the app to
`%LOCALAPPDATA%\Programs\AmirHesab` and creates the shortcut
**«حسابداری و انبارداری امیر»** on the desktop and in the Start menu.
No administrator rights are needed and the app is registered in
*Settings → Apps* so it can be removed normally.

If an older version is already installed, the same installer **updates** it:
it backs up your data first, then replaces only the program files. Your database
is never deleted.

### Option 2 — portable (no installation)

Open the `app` folder and run `AmirHesab.exe`. Data is still stored in
`%LOCALAPPDATA%\AmirHesab`, so you can move the folder anywhere.

An English step-by-step copy of this guide ships inside the package as
`INSTALL.txt` (and a Persian one as `README-نصب.txt`).

---

## First run

1. **Settings** tab → enter your shop name → **Save**.
2. **Settings** tab → set the opening cash amount (optional).
3. Record your first stock with a **purchase invoice** (Purchase tab), or add
   products manually in the Inventory tab.
4. Sell from the **Sales** tab and keep the cash box up to date in the
   **Cash box** tab.

---

## Page guide

Screenshots of every page, taken from the current Qt interface with sample data
(`python tools\screenshot_demo.py` regenerates them):

| | |
|---|---|
| ![](docs/shot-1-dashboard.png) **Dashboard** | ![](docs/shot-3-sale.png) **Sales invoice** |
| ![](docs/shot-2-purchase.png) **Purchase invoice** | ![](docs/shot-4-inventory.png) **Inventory** |
| ![](docs/shot-5-reports.png) **Monthly report** | ![](docs/shot-6-cash.png) **Services & expenses** |
| ![](docs/shot-9-till.png) **Cash box** | ![](docs/shot-10-parties.png) **Customers & suppliers** |
| ![](docs/shot-8-history.png) **Invoice history** | ![](docs/shot-13-returns.png) **Returns** |
| ![](docs/shot-14-cheques.png) **Cheques** | ![](docs/shot-15-warehouses.png) **Warehouses** |

**Dashboard** — today's and this month's profit, sales, expenses, stock value,
cash balance, receivables/payables, the last 6 months and the latest invoices.

**Sales** — pick the date, type part of a product name to get every matching
product with stock and average cost, then quantity and unit price.
*Type part of the customer name* (e.g. `حسینی`) and a list of matching
customers opens with their balance; choosing one adds the invoice to that exact
customer account. The payment field supports cash, credit, or part payment —
the remainder becomes the customer's debt and can be settled later from the
cash box. Lines can be edited or removed before saving; every line shows profit,
stock after the sale and a warning when the purchase price changed.

**Purchase (invoice)** — vending a supplier invoice; unknown products are
created automatically, stock and average cost are updated, and invoice numbers
are unique.

**Invoice history** — all purchase and sales invoices; open, edit or delete one
(stock and monthly profit are corrected automatically).

**Services & expenses** — services (income without goods) and expenses
(rent, utilities, repairs, …) with categories; edit or delete any row.

**Inventory** — products with stock, average cost, last purchase price, stock
value; fixed/archived products, cardex (movement history), **product movements**
(every in/out with date, purchase price, sale price and per-row profit) and
reorder level.

**Warehouses** — several warehouses with separate stock and average cost,
transfer between warehouses (cost value is preserved), stock counting,
idle-stock and below-reorder-level reports.

**Monthly report** — a daily (14/30 days) and weekly (12 weeks) **profit chart**
that includes returns, services and expenses; key KPI cards at the top; goods
profit + services − expenses for every month, plus the detailed rows of that
month.

**Cash box** — cash balance, receipts, payments and the whole cash ledger. See
[Cash box](#cash-box).

**Returns** — sales and purchase returns with their own document number,
items, return price and cash settlement; stock, cost, profit and the party
account are corrected automatically.

**Cheques** — incoming/outgoing cheques with issue and due dates, bank, serial
number and status (open, cleared, bounced, cancelled). A cheque affects the
cash box only when it is cleared.

**Settings & backup** — shop name, Persian digits, login PIN, invoice
numbering, backup/restore, database download/upload, app update, about, **the
auto-backup folder**, startup/shutdown sounds and the **phone view** over Wi-Fi.

---

## Returns, cheques and sharing

- **Returns** live under *Invoice → Returns*. Add the returned items, their
  return price and any cash refunded; the rest goes back to the party account.
- **Cheques** live under *Cash box → Cheques & due dates*. Near-due cheques are
  highlighted; a reminder message can be sent from the customer account.
- In **Invoice history**, open an invoice to save it as **PDF**, print it on an
  **80 mm thermal printer**, or send it via **WhatsApp/SMS** (the customer phone
  number is used, and the message is copied if no messaging app opens).
- **Auto-backup:** choose any folder in Settings; every close writes
  `AmirHesab-backup-1405-08-09-23-59.db` (Jalali date, 24-hour time), so the
  latest file is easy to find. Point it at OneDrive/Google Drive for an off-site
  copy.
- **Phone view:** enable it in Settings; a read-only, token-protected dashboard
  opens on your Wi-Fi so you can check today's sales from a phone.

![Returns](docs/shot-13-returns.png)

![Cheques](docs/shot-14-cheques.png)

---

## Customers and suppliers

Any name typed on an invoice or payment becomes a customer/supplier account.
Balances are always computed from invoices and payments, so editing or deleting
an invoice immediately corrects the account.

- **Customers and suppliers** page: list with running balance, type
  (customer / supplier / both), phone, last movement and status.
- **Statement of account** (double-click a row): rows with debit/credit and a
  running balance, date range filter, print, HTML and CSV export, and a
  "record payment" button.
- Selecting a row shows the **items of that invoice** (product, quantity, unit
  price, line total) right below the ledger, so you can see exactly what the
  invoice contained without leaving the page.
- The **printed statement** writes every document in order: date and invoice
  number, then its items with each price, then a thin separator line, then the
  next invoice; receipts and payments appear with their date, document number
  and reason. It ends with **جمع فاکتورها / جمع خدمات / جمع دریافتی‌ها /
  جمع پرداختی‌ها / جمع کل** and a sentence such as
  «محمد حسینی ۲۶۰٬۰۰۰ تومان بدهکار است» (or *طلبکار است*).
- A **service** that is not fully paid adds its remainder to the party account,
  so it shows up in the statement and in the total owed to you.

![Statement of account with invoice items](docs/shot-11-statement.png)

- Renaming an account updates all of its old documents; deleting is refused when
  the account has history (archive it instead).

---

## Cash box

The cash box page is the single place for money movements:

- **Pick a customer** by typing part of the name, then:
  - **Receive from this customer** — any amount; receiving more than the
    balance leaves a credit on the account,
  - **Settle the whole account** — fills in the full balance,
  - **Add amount to the account** — this is a **payment to the customer**:
    money leaves the cash box and is recorded on their account (refund,
    store credit or settling what you owe them), with a note explaining why.
- **Pay to a supplier** — money leaves the cash box and reduces what you owe.
- **Deposit** to or **withdraw** from the cash box manually.
- Every receipt and payment gets a **document number** (`دریافت-1405-0003`,
  `پرداخت-1405-0001`); the cash-box search box finds rows by that number, by
  name or by note.
- The ledger shows receipts, payments, invoice payments, services, expenses and
  manual deposits/withdrawals with the running cash balance.
- **Edit or delete any row** (select it and use the buttons, or double-click).
  Cash balance and the customer account are recalculated automatically.
  Rows that belong to an invoice are protected — edit the invoice instead, so
  stock/profit and the payment stay consistent.
- Set the **opening cash balance**, print the ledger, export CSV.

---

## Right-to-left text and mixed Persian/English

Product names and sentences often mix Persian with English or numbers
(`iPhone 13 گوشی دست دوم`, `کابل USB نوع C`). Tk/Windows already shapes and
reorders Persian, but it chooses the paragraph direction from the **first**
character, so a line starting with a Latin word used to read inside-out.

The app now wraps every *displayed* line that contains Persian with the Unicode
RLE/PDF direction controls (`amirhesab/ui/rtl.py`), which forces a
right-to-left paragraph while leaving Latin words, numbers and file paths in
their own left-to-right order. The wrapping is applied centrally to labels,
buttons, tables, card titles, messages and window content, line by line, and it
is never applied to text the user types or to stored data — so search, sorting
and the database stay untouched. This replaces the earlier `python-bidi`
pre-processing, which reversed already-shaped text, and removes the runtime
dependency on it.

---

## Backup, restore and moving to a new computer

```
%LOCALAPPDATA%\AmirHesab\amirhesab.db        the database (everything)
%LOCALAPPDATA%\AmirHesab\backups\            automatic/manual backups
%LOCALAPPDATA%\Programs\AmirHesab\           the program itself (safe to replace)
```

The data folder is **outside** the program folder, so install, update and
uninstall never touch it.

**A backup is one single file and it holds the whole shop:** products and the
stock of every warehouse, purchase/sales invoices with all their lines and
documents, returns, services, expenses, customers and suppliers with their
balances, receipts and payments, cash-box rows, cheques, the automatic document
numbers, **every setting** (shop name, phone, address, theme, font size, number
format, backup folder, phone-view token) and **the login PIN**.

### Taking a backup

- Settings → *Data and backup* → **⬇️ Download database** — save it anywhere
  (USB stick, cloud folder, another PC).
- Settings → *Automatic backup* → **Backup now**, or just set a folder there: a
  file named `AmirHesab-backup-1405-08-09-23-59.db` is written every time the
  app closes (the last 10 stay).
- The app also backs itself up automatically before every update and before
  upgrading the data structure.

### Restoring on a fresh install (tested end to end)

1. Install the app on the new computer and open it once.
2. Settings → *Data and backup* → **⬆️ Upload database** (for any `.db` file) or
   **♻️ Restore from backup** (to pick one of the files in the backups folder).
3. The app shows what the file contains — shop name, record counts, and whether
   it carries a login PIN — takes a safety copy of the current data, replaces it
   and restarts itself.

After the restart everything is back: invoices and documents, stock, customers,
cash box and settings. The app asks for the **same PIN that was stored in the
backup** (if the backup had one). A backup taken by an older version is upgraded
automatically on first start, and a damaged or unknown file is refused instead
of being installed.

---

## Logins, users and password recovery

The app ships with one **owner account: `admin` / `1111`**. The very first
sign-in must replace **both** the username and the password before the main
window opens; after that the default stops working and later sign-ins are never
interrupted. Passwords are stored as salted PBKDF2-SHA256 hashes inside the data
file, so a backup carries them too; five wrong tries lock the window for 30
seconds.

The owner creates more accounts in **Settings → Users**. *Admins* and *users* get
sales, purchases, stock, customers and reports, but **not** Settings, the
backup/database tools or user management — only the owner has those. The owner
account can never be deleted, disabled or demoted.

**Forgot the password?** The app runs locally (no server, no e-mail, no SMS), so
recovery is a command only the computer's owner can run. Open **PowerShell** (no
administrator rights needed) and run:

```powershell
& "$env:LOCALAPPDATA\Programs\AmirHesab\AmirHesab.exe" --set-pin 0000
```

That resets the main admin to `admin` / `0000`; sign in, change the password and
shop data stays untouched. From source use `python main.py --set-pin 0000`.
`--reset-pin` instead removes every account, so the next launch starts again
with `admin` / `1111` and the forced change.

Only **one copy** of the app can run at a time: launching a second one shows
“the program is already running” and closes.

---

## Updating

- **From inside the app** (1.3.0 and newer): Settings → **Check and update**.
  The app fetches the latest release from GitHub, backs up your data, installs
  silently and restarts.
- **Manually**: download the new zip from Releases and run `install.cmd` — no
  need to uninstall the old version. Details: [docs/UPDATE.md](docs/UPDATE.md).

> Note for maintainers: publishing a release is described in
> [README.fa.md](README.fa.md#انتشار-نسخهٔ-جدید-روی-گیتهاب).

---

## Build from source

Requirements: Python 3.11+, Windows. The user interface is built on **PySide6 / Qt**,
so `PySide6>=6.7` is a runtime dependency too and comes with `requirements-dev.txt`;
SQLite ships with Python itself.

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe main.py
```

Build the Windows executable and the setup package (runs the tests first):

```bat
powershell -NoProfile -ExecutionPolicy Bypass -File build\make_release.ps1
```

The version number lives in exactly one place: `VERSION` in
`amirhesab/__init__.py`. The build script stamps it into the installer, the
executable and the zip name.

## Tests

```bat
.venv\Scripts\python.exe -m pytest -q
```

The suite covers invoices, stock, migrations, search, parties, the cash box,
RTL/bidi handling, the sales customer picker, printing and the UI navigation.
`main.py --selftest` runs the legacy Tk checks against a real window,
`main.py --selftest-qt` builds every Qt page offscreen and exercises purchase,
sale, partial payment, cheque, return, warehouse transfer, stock counting,
reorder levels, the profit chart, service income, invoice history, theme
contrast, the printed header and every dialog (40 checks,
used by the build script), and `main.py --selftest-core` does the logic checks
without a display.

Regenerate the documentation screenshots with sample data:

```bat
.venv\Scripts\python.exe tools\screenshot_demo.py
```

## Project structure

```
amirhesab/__init__.py        app name and VERSION
amirhesab/core/              database, services (business rules), jalali dates,
                             text normalisation/search, printing, updater
amirhesab/qt/                PySide6/Qt interface: app shell, pages, shared dialogs, QSS
amirhesab/ui/                legacy Tk interface (kept for the old selftest), theme, rtl
main.py                      entry point (GUI, selftests, --reset-pin, --version)
installer/                   install/uninstall/reset-PIN scripts and guides
build/                       PyInstaller spec and the release build script
tests/                       test suite (pytest / unittest)
docs/                        screenshots, release notes, update guide
tools/                       development helpers (icon, screenshots)
```

## Troubleshooting

| Problem | Fix |
|---|---|
| The installer says the `app` folder is missing | Extract the whole zip first; run `install.cmd` from the extracted folder. |
| Nothing happens after double-clicking `install.cmd` | Right-click → *Run with PowerShell*, or run `powershell -ExecutionPolicy Bypass -File install.ps1`. |
| Windows SmartScreen warning | *More info* → *Run anyway* (the exe is not code-signed). |
| Wrong characters in the command prompt | The installer prints English exactly for this reason; the app itself is Persian inside its own window. |
| Persian text looks reversed somewhere | Report the page and the exact text; direction is handled centrally in `amirhesab/ui/rtl.py`. |
| Data does not open after copying a PC | Copy the whole `%LOCALAPPDATA%\AmirHesab` folder, not only the exe. |
| Forgot the PIN | Run `& "$env:LOCALAPPDATA\Programs\AmirHesab\AmirHesab.exe" --set-pin 0000` in PowerShell (see [Login PIN](#logins-users-and-password-recovery)). |
| Moving to a new PC | Take a backup, install the app there, then **Upload database** with that file. |

---

Version 1.8.1 — see [docs/RELEASE-1.8.1.md](docs/RELEASE-1.8.1.md) for what changed.
(The invoice print with discount, shipping and remainder:)

![Printed sales invoice](docs/shot-12-invoice-print.png)
