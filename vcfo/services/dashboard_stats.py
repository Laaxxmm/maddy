from datetime import date
from sqlalchemy import func
from extensions import db
from vcfo.models.client import Client
from vcfo.models.compliance import ComplianceItem
from vcfo.models.accounting import AccountingItem
from vcfo.models.audit import AuditItem


def get_dashboard_stats(user=None):
    """Get aggregate stats for the dashboard. If user is staff, filter to assigned clients."""
    client_query = Client.query.filter_by(is_active=True)
    if user and not user.is_admin:
        client_query = client_query.filter_by(assigned_to=user.id)

    client_ids = [c.id for c in client_query.all()]

    total_clients = len(client_ids)

    if not client_ids:
        return {
            "total_clients": 0,
            "overdue_compliance": 0,
            "pending_compliance": 0,
            "in_progress_accounting": 0,
            "pending_audit": 0,
        }

    # Overdue compliance: due_date < today AND status is Pending
    overdue_compliance = ComplianceItem.query.filter(
        ComplianceItem.client_id.in_(client_ids),
        ComplianceItem.due_date < date.today(),
        ComplianceItem.status.in_(["Pending", "In Progress"]),
    ).count()

    pending_compliance = ComplianceItem.query.filter(
        ComplianceItem.client_id.in_(client_ids),
        ComplianceItem.status == "Pending",
    ).count()

    in_progress_accounting = AccountingItem.query.filter(
        AccountingItem.client_id.in_(client_ids),
        AccountingItem.status.in_(["Not Started", "In Progress"]),
    ).count()

    pending_audit = AuditItem.query.filter(
        AuditItem.client_id.in_(client_ids),
        AuditItem.status.in_(["Not Started", "In Progress"]),
    ).count()

    return {
        "total_clients": total_clients,
        "overdue_compliance": overdue_compliance,
        "pending_compliance": pending_compliance,
        "in_progress_accounting": in_progress_accounting,
        "pending_audit": pending_audit,
    }


def get_client_summary(user=None):
    """Get per-client summary for the dashboard table."""
    client_query = Client.query.filter_by(is_active=True)
    if user and not user.is_admin:
        client_query = client_query.filter_by(assigned_to=user.id)

    clients = client_query.order_by(Client.name).all()
    summaries = []

    for client in clients:
        total_comp = len(client.compliance_items)
        done_comp = sum(1 for i in client.compliance_items if i.status == "Completed")
        overdue_comp = sum(
            1 for i in client.compliance_items
            if i.due_date and i.due_date < date.today() and i.status in ("Pending", "In Progress")
        )

        total_acct = len(client.accounting_items)
        done_acct = sum(1 for i in client.accounting_items if i.status == "Completed")

        total_audit = len(client.audit_items)
        done_audit = sum(1 for i in client.audit_items if i.status in ("Completed", "Not Applicable"))

        summaries.append({
            "client": client,
            "compliance_total": total_comp,
            "compliance_done": done_comp,
            "compliance_overdue": overdue_comp,
            "accounting_total": total_acct,
            "accounting_done": done_acct,
            "audit_total": total_audit,
            "audit_done": done_audit,
        })

    return summaries
