from datetime import date
from extensions import db
from vcfo.models.compliance import ComplianceItem
from vcfo.models.accounting import AccountingItem
from vcfo.models.audit import AuditItem

MONTH_NAMES = [
    "Apr", "May", "Jun", "Jul", "Aug", "Sep",
    "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"
]

MONTH_FULL = [
    "April", "May", "June", "July", "August", "September",
    "October", "November", "December", "January", "February", "March"
]


def _fy_months(fy_str):
    """Return list of (year, month_num) for Apr-Mar of given FY like '2024-25'."""
    start_year = int(fy_str.split("-")[0])
    months = []
    for m in range(4, 13):  # Apr(4) to Dec(12)
        months.append((start_year, m))
    for m in range(1, 4):   # Jan(1) to Mar(3)
        months.append((start_year + 1, m))
    return months


def _next_month(year, month):
    if month == 12:
        return (year + 1, 1)
    return (year, month + 1)


def _safe_date(year, month, day):
    """Create date, clamping day to valid range for the month."""
    import calendar
    max_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, max_day))


def _quarter_label(month):
    if month in (4, 5, 6):
        return "Q1"
    elif month in (7, 8, 9):
        return "Q2"
    elif month in (10, 11, 12):
        return "Q3"
    else:
        return "Q4"


def _month_label(year, month):
    """e.g. 'Apr-2024'"""
    names = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
             7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"}
    return f"{names[month]}-{year}"


def populate_compliance_items(client):
    """Auto-populate all compliance tracker items for a client's financial year."""
    fy = client.financial_year
    start_year = int(fy.split("-")[0])
    end_year = start_year + 1
    months = _fy_months(fy)
    items = []

    # --- GST Returns ---

    # GSTR-1 (monthly) - due 11th of next month
    for year, month in months:
        ny, nm = _next_month(year, month)
        items.append(ComplianceItem(
            client_id=client.id,
            category="GST",
            item_name=f"GSTR-1 - {_month_label(year, month)}",
            period=_month_label(year, month),
            due_date=_safe_date(ny, nm, 11),
        ))

    # GSTR-3B (monthly) - due 20th of next month
    for year, month in months:
        ny, nm = _next_month(year, month)
        items.append(ComplianceItem(
            client_id=client.id,
            category="GST",
            item_name=f"GSTR-3B - {_month_label(year, month)}",
            period=_month_label(year, month),
            due_date=_safe_date(ny, nm, 20),
        ))

    # GSTR-9 (annual) - due 31st December of end year
    items.append(ComplianceItem(
        client_id=client.id,
        category="GST",
        item_name=f"GSTR-9 - FY {fy}",
        period="Annual",
        due_date=date(end_year, 12, 31),
    ))

    # --- TDS ---

    # TDS Payments (monthly) - due 7th of next month, March due 30th April
    for year, month in months:
        ny, nm = _next_month(year, month)
        if month == 3:  # March
            due = date(year, 4, 30)
        else:
            due = _safe_date(ny, nm, 7)
        items.append(ComplianceItem(
            client_id=client.id,
            category="TDS",
            item_name=f"TDS Payment - {_month_label(year, month)}",
            period=_month_label(year, month),
            due_date=due,
        ))

    # TDS Returns - Form 26Q, 24Q, 27Q (quarterly)
    # Q1(Apr-Jun): due 31 Jul, Q2(Jul-Sep): due 31 Oct, Q3(Oct-Dec): due 31 Jan, Q4(Jan-Mar): due 31 May
    quarter_dues = {
        "Q1": date(start_year, 7, 31),
        "Q2": date(start_year, 10, 31),
        "Q3": date(end_year, 1, 31),
        "Q4": date(end_year, 5, 31),
    }
    tds_forms = [
        ("Form 140 (26Q)", "26Q"),
        ("Form 138 (24Q)", "24Q"),
        ("Form 144 (27Q)", "27Q"),
    ]
    for form_label, form_code in tds_forms:
        for q, due in quarter_dues.items():
            items.append(ComplianceItem(
                client_id=client.id,
                category="TDS",
                item_name=f"{form_label} - {q} FY {fy}",
                period=q,
                due_date=due,
            ))

    # Form 16 - due 15th June
    items.append(ComplianceItem(
        client_id=client.id,
        category="TDS",
        item_name=f"Form 130 (16) - FY {fy}",
        period="Annual",
        due_date=date(end_year, 6, 15),
    ))

    # Form 16A - quarterly, due 15 days after TDS return due date
    form16a_dues = {
        "Q1": date(start_year, 8, 15),
        "Q2": date(start_year, 11, 15),
        "Q3": date(end_year, 2, 15),
        "Q4": date(end_year, 6, 15),
    }
    for q, due in form16a_dues.items():
        items.append(ComplianceItem(
            client_id=client.id,
            category="TDS",
            item_name=f"Form 131 (16A) - {q} FY {fy}",
            period=q,
            due_date=due,
        ))

    # --- Income Tax ---

    # Advance Tax installments
    advance_tax_dues = [
        ("15% Installment", date(start_year, 6, 15)),
        ("45% Installment", date(start_year, 9, 15)),
        ("75% Installment", date(start_year, 12, 15)),
        ("100% Installment", date(end_year, 3, 15)),
    ]
    for label, due in advance_tax_dues:
        items.append(ComplianceItem(
            client_id=client.id,
            category="Income Tax",
            item_name=f"Advance Tax - {label} - FY {fy}",
            period="Annual",
            due_date=due,
        ))

    # Self-Assessment Tax
    items.append(ComplianceItem(
        client_id=client.id,
        category="Income Tax",
        item_name=f"Self-Assessment Tax - FY {fy}",
        period="Annual",
        due_date=date(end_year, 7, 31),
    ))

    # ITR Filing
    audit_entities = ["Pvt Ltd", "LLP", "Public Ltd"]
    itr_due = date(end_year, 10, 31) if client.entity_type in audit_entities else date(end_year, 7, 31)
    items.append(ComplianceItem(
        client_id=client.id,
        category="Income Tax",
        item_name=f"Return Filing (ITR) - FY {fy}",
        period="Annual",
        due_date=itr_due,
    ))

    # Tax Audit Report - due 30th Sep (for entities requiring audit)
    items.append(ComplianceItem(
        client_id=client.id,
        category="Income Tax",
        item_name=f"Tax Audit Report - FY {fy}",
        period="Annual",
        due_date=date(end_year, 9, 30),
    ))

    # --- Reconciliation Items ---
    reconciliation_items = [
        "Books vs 26Q / 24Q",
        "TDS Payable vs TDS Filed",
        "Books vs 26AS",
        "Books vs AIS",
        "Books vs Turnover Declared",
    ]
    for item_name in reconciliation_items:
        items.append(ComplianceItem(
            client_id=client.id,
            category="Reconciliation",
            item_name=f"{item_name} - FY {fy}",
            period="Annual",
            due_date=None,
        ))

    db.session.bulk_save_objects(items)
    db.session.commit()


def populate_accounting_items(client):
    """Auto-populate accounting tracker items for all 12 months of the FY."""
    months = _fy_months(client.financial_year)
    items = []

    for year, month in months:
        ml = _month_label(year, month)
        for item_name in AccountingItem.ITEM_TYPES:
            items.append(AccountingItem(
                client_id=client.id,
                month=ml,
                item_name=item_name,
            ))

    # Add closing entries for March only
    last_year, last_month = months[-1]
    items.append(AccountingItem(
        client_id=client.id,
        month=_month_label(last_year, last_month),
        item_name="Closing Entries",
    ))

    db.session.bulk_save_objects(items)
    db.session.commit()


def populate_audit_items(client):
    """Auto-populate all audit checklist items for a client."""
    items = []
    for category, item_names in AuditItem.AUDIT_ITEMS.items():
        for item_name in item_names:
            items.append(AuditItem(
                client_id=client.id,
                category=category,
                item_name=item_name,
            ))

    db.session.bulk_save_objects(items)
    db.session.commit()


def populate_all(client):
    """Populate all three tracker types for a client."""
    populate_compliance_items(client)
    populate_accounting_items(client)
    populate_audit_items(client)
