from datetime import date, timedelta
from sqlalchemy import func
from extensions import db
from nobrokerhood.models.transaction import Transaction
from nobrokerhood.models.category import TransactionCategory


def get_dashboard_stats():
    """Aggregate financial stats for the NoBrokerHood dashboard."""
    total_income = db.session.query(
        func.coalesce(func.sum(Transaction.amount), 0)
    ).filter(Transaction.type == "income").scalar()

    total_expenses = db.session.query(
        func.coalesce(func.sum(Transaction.amount), 0)
    ).filter(Transaction.type == "expense").scalar()

    # Collections = maintenance-category income
    maint_cat = TransactionCategory.query.filter_by(name="Maintenance").first()
    total_collections = 0
    if maint_cat:
        total_collections = db.session.query(
            func.coalesce(func.sum(Transaction.amount), 0)
        ).filter(
            Transaction.type == "income",
            Transaction.category_id == maint_cat.id,
        ).scalar()

    total_transactions = Transaction.query.count()

    # Monthly trend (last 12 months)
    monthly_trend = []
    today = date.today()
    for i in range(11, -1, -1):
        # First day of month, i months ago
        m = today.month - i
        y = today.year
        while m <= 0:
            m += 12
            y -= 1

        month_start = date(y, m, 1)
        if m == 12:
            month_end = date(y + 1, 1, 1)
        else:
            month_end = date(y, m + 1, 1)

        income = db.session.query(
            func.coalesce(func.sum(Transaction.amount), 0)
        ).filter(
            Transaction.type == "income",
            Transaction.date >= month_start,
            Transaction.date < month_end,
        ).scalar()

        expense = db.session.query(
            func.coalesce(func.sum(Transaction.amount), 0)
        ).filter(
            Transaction.type == "expense",
            Transaction.date >= month_start,
            Transaction.date < month_end,
        ).scalar()

        monthly_trend.append({
            "month": month_start.strftime("%b %Y"),
            "income": float(income),
            "expense": float(expense),
        })

    # Category breakdown for expenses
    category_breakdown = []
    rows = db.session.query(
        TransactionCategory.name,
        func.sum(Transaction.amount),
    ).join(Transaction, Transaction.category_id == TransactionCategory.id).filter(
        Transaction.type == "expense",
    ).group_by(TransactionCategory.name).all()

    for name, total in rows:
        category_breakdown.append({"category": name, "amount": float(total)})

    # Recent transactions
    recent = Transaction.query.order_by(Transaction.date.desc()).limit(20).all()

    return {
        "total_income": float(total_income),
        "total_expenses": float(total_expenses),
        "total_collections": float(total_collections),
        "total_transactions": total_transactions,
        "monthly_trend": monthly_trend,
        "category_breakdown": category_breakdown,
        "recent_transactions": recent,
    }
