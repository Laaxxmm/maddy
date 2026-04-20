"""Parse NoBrokerHood CSV export files into transaction dicts."""

import csv
from datetime import datetime


# Common column name mappings (NoBrokerHood exports vary)
DATE_COLS = {"date", "transaction date", "txn date", "payment date", "receipt date"}
AMOUNT_COLS = {"amount", "total", "value", "paid amount", "receipt amount"}
DESC_COLS = {"description", "particulars", "narration", "details", "remarks"}
TYPE_COLS = {"type", "transaction type", "txn type", "cr/dr"}
UNIT_COLS = {"unit", "flat", "flat no", "unit no", "apartment"}
MEMBER_COLS = {"member", "name", "resident", "member name", "owner"}
MODE_COLS = {"mode", "payment mode", "payment method", "method"}
REF_COLS = {"reference", "ref no", "reference no", "cheque no", "utr", "transaction id"}
CATEGORY_COLS = {"category", "head", "account head", "ledger"}


def _match_col(header, candidates):
    """Find which column header matches a set of candidate names."""
    h = header.strip().lower()
    for c in candidates:
        if h == c:
            return True
    return False


def _parse_date(val):
    """Try common date formats."""
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%d-%b-%Y", "%d %b %Y"):
        try:
            return datetime.strptime(val.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _parse_amount(val):
    """Parse amount string, removing commas and currency symbols."""
    val = val.strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    try:
        return abs(float(val))
    except ValueError:
        return 0.0


def parse_csv(filepath):
    """Parse a CSV file and return a list of transaction dicts."""
    records = []

    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        headers = next(reader, None)
        if not headers:
            return records

        # Map column indices
        col_map = {}
        for idx, h in enumerate(headers):
            hl = h.strip().lower()
            if _match_col(h, DATE_COLS):
                col_map["date"] = idx
            elif _match_col(h, AMOUNT_COLS):
                col_map["amount"] = idx
            elif _match_col(h, DESC_COLS):
                col_map["description"] = idx
            elif _match_col(h, TYPE_COLS):
                col_map["type"] = idx
            elif _match_col(h, UNIT_COLS):
                col_map["unit_number"] = idx
            elif _match_col(h, MEMBER_COLS):
                col_map["member_name"] = idx
            elif _match_col(h, MODE_COLS):
                col_map["payment_mode"] = idx
            elif _match_col(h, REF_COLS):
                col_map["reference_no"] = idx
            elif _match_col(h, CATEGORY_COLS):
                col_map["category"] = idx

        if "date" not in col_map or "amount" not in col_map:
            raise ValueError(
                "CSV must have at least 'Date' and 'Amount' columns. "
                f"Found columns: {', '.join(headers)}"
            )

        for row in reader:
            if not row or all(c.strip() == "" for c in row):
                continue

            dt = _parse_date(row[col_map["date"]]) if col_map.get("date") is not None else None
            if dt is None:
                continue

            amount = _parse_amount(row[col_map["amount"]])
            if amount == 0:
                continue

            desc = row[col_map["description"]].strip() if "description" in col_map else "Transaction"

            # Determine type
            txn_type = "expense"
            if "type" in col_map:
                t = row[col_map["type"]].strip().lower()
                if t in ("income", "cr", "credit", "receipt"):
                    txn_type = "income"

            record = {
                "date": dt,
                "amount": amount,
                "description": desc,
                "type": txn_type,
                "unit_number": row[col_map["unit_number"]].strip() if "unit_number" in col_map and col_map["unit_number"] < len(row) else None,
                "member_name": row[col_map["member_name"]].strip() if "member_name" in col_map and col_map["member_name"] < len(row) else None,
                "payment_mode": row[col_map["payment_mode"]].strip() if "payment_mode" in col_map and col_map["payment_mode"] < len(row) else None,
                "reference_no": row[col_map["reference_no"]].strip() if "reference_no" in col_map and col_map["reference_no"] < len(row) else None,
                "category": row[col_map["category"]].strip() if "category" in col_map and col_map["category"] < len(row) else None,
            }
            records.append(record)

    return records
