"""Parse NoBrokerHood PDF report files into transaction dicts."""

from datetime import datetime
import pdfplumber


def _parse_date(val):
    """Try common date formats."""
    if not val:
        return None
    val = str(val).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%d-%b-%Y", "%d %b %Y"):
        try:
            return datetime.strptime(val, fmt).date()
        except ValueError:
            continue
    return None


def _parse_amount(val):
    """Parse amount string."""
    if not val:
        return 0.0
    val = str(val).strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    try:
        return abs(float(val))
    except ValueError:
        return 0.0


def parse_pdf(filepath):
    """Extract tables from PDF and return transaction dicts."""
    records = []

    with pdfplumber.open(filepath) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables()
            for table in tables:
                if not table or len(table) < 2:
                    continue

                headers = [str(h).strip().lower() if h else "" for h in table[0]]

                # Find column indices
                date_idx = None
                amount_idx = None
                desc_idx = None
                type_idx = None

                for i, h in enumerate(headers):
                    if h in ("date", "transaction date", "txn date", "payment date"):
                        date_idx = i
                    elif h in ("amount", "total", "value", "paid amount"):
                        amount_idx = i
                    elif h in ("description", "particulars", "narration", "details"):
                        desc_idx = i
                    elif h in ("type", "transaction type", "cr/dr"):
                        type_idx = i

                if date_idx is None or amount_idx is None:
                    continue

                for row in table[1:]:
                    if not row or len(row) <= max(date_idx, amount_idx):
                        continue

                    dt = _parse_date(row[date_idx])
                    if dt is None:
                        continue

                    amount = _parse_amount(row[amount_idx])
                    if amount == 0:
                        continue

                    desc = str(row[desc_idx]).strip() if desc_idx is not None and desc_idx < len(row) and row[desc_idx] else "PDF Transaction"

                    txn_type = "expense"
                    if type_idx is not None and type_idx < len(row) and row[type_idx]:
                        t = str(row[type_idx]).strip().lower()
                        if t in ("income", "cr", "credit", "receipt"):
                            txn_type = "income"

                    records.append({
                        "date": dt,
                        "amount": amount,
                        "description": desc,
                        "type": txn_type,
                    })

    return records
