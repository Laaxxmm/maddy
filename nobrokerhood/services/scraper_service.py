"""Playwright-based scraper for NoBrokerHood financial data."""

import logging
from datetime import datetime
from playwright.sync_api import sync_playwright

from extensions import db
from nobrokerhood.models.settings import NbhSettings
from nobrokerhood.models.scrape_session import ScrapeSession
from nobrokerhood.models.transaction import Transaction
from nobrokerhood.models.category import TransactionCategory
from litigation.services.encryption_service import decrypt

logger = logging.getLogger(__name__)


def run_scrape(app, session_id):
    """Run the NoBrokerHood scraper in a background thread.

    Args:
        app: Flask application instance (for app context)
        session_id: ID of the ScrapeSession to update
    """
    with app.app_context():
        session_obj = ScrapeSession.query.get(session_id)
        if not session_obj:
            return

        settings = NbhSettings.get()
        username = settings.nbh_username
        password = decrypt(settings.nbh_password_enc) if settings.nbh_password_enc else ""

        if not username or not password:
            session_obj.status = "failed"
            session_obj.error_message = "NoBrokerHood credentials not configured."
            session_obj.completed_at = datetime.utcnow()
            db.session.commit()
            return

        try:
            records = _scrape_transactions(username, password)
            session_obj.records_found = len(records)

            added = 0
            for r in records:
                # Deduplicate
                exists = Transaction.query.filter_by(
                    date=r["date"],
                    amount=r["amount"],
                    description=r["description"],
                    reference_no=r.get("reference_no"),
                ).first()
                if exists:
                    continue

                # Resolve category
                cat_id = None
                if r.get("category"):
                    cat = TransactionCategory.query.filter_by(name=r["category"]).first()
                    if cat:
                        cat_id = cat.id

                txn = Transaction(
                    date=r["date"],
                    type=r.get("type", "expense"),
                    category_id=cat_id,
                    description=r["description"],
                    amount=r["amount"],
                    unit_number=r.get("unit_number"),
                    member_name=r.get("member_name"),
                    payment_mode=r.get("payment_mode"),
                    reference_no=r.get("reference_no"),
                    source="scrape",
                    scrape_session_id=session_id,
                    raw_data=str(r),
                )
                db.session.add(txn)
                added += 1

            db.session.commit()

            session_obj.records_added = added
            session_obj.status = "success"
            session_obj.completed_at = datetime.utcnow()

            # Update last scrape timestamp
            settings.last_scrape_at = datetime.utcnow()
            db.session.commit()

            logger.info("Scrape session %d: found=%d, added=%d", session_id, len(records), added)

        except Exception as e:
            logger.exception("Scrape session %d failed", session_id)
            session_obj.status = "failed"
            session_obj.error_message = str(e)
            session_obj.completed_at = datetime.utcnow()
            db.session.commit()


def _scrape_transactions(username, password):
    """Use Playwright to login to NoBrokerHood and extract financial data.

    NOTE: NoBrokerHood's page structure may change. This scraper targets
    the financial/accounts section. Adjust selectors as needed.
    """
    records = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        try:
            # Navigate to NoBrokerHood login
            page.goto("https://www.nobrokerhood.com/", timeout=30000)
            page.wait_for_load_state("networkidle", timeout=15000)

            # Look for login button / link and navigate
            # NoBrokerHood uses phone-based OTP login typically
            # This scraper attempts the management committee login flow
            login_link = page.query_selector('a[href*="login"], button:has-text("Login")')
            if login_link:
                login_link.click()
                page.wait_for_load_state("networkidle", timeout=15000)

            # Fill credentials (adjust selectors based on actual login page)
            username_input = page.query_selector('input[type="email"], input[type="tel"], input[name="username"], input[name="email"]')
            if username_input:
                username_input.fill(username)

            password_input = page.query_selector('input[type="password"]')
            if password_input:
                password_input.fill(password)

            submit_btn = page.query_selector('button[type="submit"], input[type="submit"]')
            if submit_btn:
                submit_btn.click()
                page.wait_for_load_state("networkidle", timeout=15000)

            # Navigate to financial/accounts section
            # Try common navigation patterns
            accounts_link = page.query_selector(
                'a[href*="account"], a[href*="finance"], a[href*="transaction"], '
                'a:has-text("Accounts"), a:has-text("Finance"), a:has-text("Billing")'
            )
            if accounts_link:
                accounts_link.click()
                page.wait_for_load_state("networkidle", timeout=15000)

            # Extract table data
            tables = page.query_selector_all("table")
            for table in tables:
                rows = table.query_selector_all("tr")
                if len(rows) < 2:
                    continue

                # Get headers from first row
                header_cells = rows[0].query_selector_all("th, td")
                headers = [cell.inner_text().strip().lower() for cell in header_cells]

                # Find relevant columns
                date_idx = amount_idx = desc_idx = None
                for i, h in enumerate(headers):
                    if "date" in h:
                        date_idx = i
                    elif "amount" in h or "total" in h:
                        amount_idx = i
                    elif "description" in h or "particular" in h or "detail" in h:
                        desc_idx = i

                if date_idx is None or amount_idx is None:
                    continue

                for row in rows[1:]:
                    cells = row.query_selector_all("td")
                    if len(cells) <= max(date_idx, amount_idx):
                        continue

                    date_str = cells[date_idx].inner_text().strip()
                    amount_str = cells[amount_idx].inner_text().strip()

                    dt = _parse_date_str(date_str)
                    amount = _parse_amount_str(amount_str)

                    if dt and amount > 0:
                        desc = cells[desc_idx].inner_text().strip() if desc_idx is not None and desc_idx < len(cells) else "Scraped Transaction"
                        records.append({
                            "date": dt,
                            "amount": amount,
                            "description": desc,
                            "type": "expense",
                        })

        finally:
            browser.close()

    return records


def _parse_date_str(val):
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(val.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _parse_amount_str(val):
    val = val.strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    try:
        return abs(float(val))
    except ValueError:
        return 0.0
