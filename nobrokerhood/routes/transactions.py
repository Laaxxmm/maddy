from datetime import datetime
from flask import Blueprint, render_template, request
from flask_login import login_required
from nobrokerhood.models.transaction import Transaction
from nobrokerhood.models.category import TransactionCategory

transactions_bp = Blueprint("nbh_transactions", __name__)


@transactions_bp.route("/")
@login_required
def list_transactions():
    # Filters
    txn_type = request.args.get("type", "")
    category_id = request.args.get("category", "", type=str)
    date_from = request.args.get("date_from", "")
    date_to = request.args.get("date_to", "")
    search = request.args.get("q", "")

    query = Transaction.query.order_by(Transaction.date.desc())

    if txn_type:
        query = query.filter(Transaction.type == txn_type)
    if category_id:
        query = query.filter(Transaction.category_id == int(category_id))
    if date_from:
        query = query.filter(Transaction.date >= datetime.strptime(date_from, "%Y-%m-%d").date())
    if date_to:
        query = query.filter(Transaction.date <= datetime.strptime(date_to, "%Y-%m-%d").date())
    if search:
        query = query.filter(Transaction.description.ilike(f"%{search}%"))

    transactions = query.all()
    categories = TransactionCategory.query.order_by(TransactionCategory.name).all()

    return render_template(
        "nobrokerhood/transactions/list.html",
        transactions=transactions,
        categories=categories,
        filters={
            "type": txn_type,
            "category": category_id,
            "date_from": date_from,
            "date_to": date_to,
            "q": search,
        },
    )
