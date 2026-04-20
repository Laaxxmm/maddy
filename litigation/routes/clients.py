import csv
import io
import threading
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from pathlib import Path
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, Response
from flask_login import login_required
from werkzeug.utils import secure_filename
from extensions import db
from litigation.models import Client, Notice
from litigation.services import encryption_service, folder_service

clients_bp = Blueprint("lit_clients", __name__, url_prefix="/clients")

ALLOWED_EXTENSIONS = {"pdf"}
AY_OPTIONS = [
    "AY_2017-18", "AY_2018-19", "AY_2019-20", "AY_2020-21",
    "AY_2021-22", "AY_2022-23", "AY_2023-24", "AY_2024-25", "AY_2025-26",
]


def _allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@clients_bp.route("/")
@login_required
def list_clients():
    clients = Client.query.order_by(Client.created_at.desc()).all()

    # Decrypt portal passwords for display (masked in template, revealed on click)
    decrypted_passwords = {}
    for c in clients:
        if c.portal_password_enc:
            try:
                decrypted_passwords[c.id] = encryption_service.decrypt(c.portal_password_enc)
            except Exception:
                decrypted_passwords[c.id] = None   # decryption failed

    return render_template("litigation/clients/list.html", clients=clients,
                           decrypted_passwords=decrypted_passwords)


@clients_bp.route("/add", methods=["GET", "POST"])
@login_required
def add_client():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        pan = request.form.get("pan", "").strip().upper()

        # Validation
        errors = []
        if not name:
            errors.append("Client name is required.")
        if not Client.validate_pan(pan):
            errors.append("Invalid PAN format. Must be 10 characters like ABCDE1234F.")
        if Client.query.filter_by(pan=pan).first():
            errors.append(f"A client with PAN {pan} already exists.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("litigation/clients/add.html", form=request.form)

        # Create folder
        client_folder = folder_service.create_client_folders(name, pan)

        # Collect portal credentials
        portal_username = request.form.get("portal_username", "").strip() or None
        portal_password = request.form.get("portal_password", "").strip()
        otp_strategy    = request.form.get("otp_strategy", "manual")
        otp_email       = request.form.get("otp_email", "").strip() or None

        # Encrypt password if provided
        portal_password_enc = None
        if portal_password:
            try:
                portal_password_enc = encryption_service.encrypt(portal_password)
            except Exception:
                flash("Warning: Could not encrypt portal password. Please re-enter it after saving.", "warning")

        # Save client
        client = Client(
            name=name,
            pan=pan,
            folder_path=str(client_folder),
            portal_username=portal_username,
            portal_password_enc=portal_password_enc,
            otp_strategy=otp_strategy,
            otp_email=otp_email,
        )
        db.session.add(client)
        db.session.commit()
        flash(f"Client '{name}' added successfully.", "success")
        return redirect(url_for("lit_clients.client_detail", client_id=client.id))

    return render_template("litigation/clients/add.html", form={})


@clients_bp.route("/<int:client_id>")
@login_required
def client_detail(client_id):
    client = Client.query.get_or_404(client_id)
    client_folder = Path(client.folder_path)
    assessment_years = folder_service.list_assessment_years(client_folder)

    # Also include AYs from DB that might not have folders yet
    db_ays = {n.assessment_year for n in client.notices}
    all_ays = sorted(set(assessment_years) | db_ays, reverse=True)

    # Group notices by AY
    notices_by_ay = {}
    for ay in all_ays:
        notices_by_ay[ay] = [n for n in client.notices if n.assessment_year == ay]

    return render_template(
        "litigation/clients/detail.html",
        client=client,
        assessment_years=all_ays,
        notices_by_ay=notices_by_ay,
    )


@clients_bp.route("/<int:client_id>/edit", methods=["GET", "POST"])
@login_required
def edit_client(client_id):
    client = Client.query.get_or_404(client_id)
    if request.method == "POST":
        client.name         = request.form.get("name", client.name).strip()
        client.is_active    = "is_active" in request.form
        client.otp_strategy = request.form.get("otp_strategy", "manual")
        client.otp_email    = request.form.get("otp_email", "").strip() or None

        # Portal username — update if provided
        portal_username = request.form.get("portal_username", "").strip()
        if portal_username:
            client.portal_username = portal_username

        # Portal password — only update if a new one was typed
        portal_password = request.form.get("portal_password", "").strip()
        if portal_password:
            try:
                client.portal_password_enc = encryption_service.encrypt(portal_password)
            except Exception:
                flash("Warning: Could not encrypt the new password. Existing password kept.", "warning")

        db.session.commit()
        flash("Client updated successfully.", "success")
        return redirect(url_for("lit_clients.client_detail", client_id=client.id))
    return render_template("litigation/clients/edit.html", client=client)


@clients_bp.route("/<int:client_id>/upload", methods=["GET", "POST"])
@login_required
def upload_notice(client_id):
    client = Client.query.get_or_404(client_id)

    if request.method == "POST":
        file = request.files.get("notice_file")
        if not file or not file.filename:
            flash("Please select a PDF file to upload.", "danger")
            return render_template("litigation/clients/upload_notice.html", client=client,
                                   ay_options=AY_OPTIONS, form=request.form)

        if not _allowed_file(file.filename):
            flash("Only PDF files are allowed.", "danger")
            return render_template("litigation/clients/upload_notice.html", client=client,
                                   ay_options=AY_OPTIONS, form=request.form)

        # Get form data
        assessment_year = request.form.get("assessment_year", "").strip()
        section = request.form.get("section", "").strip() or None
        notice_type = request.form.get("notice_type", "Notice").strip()
        issued_date_str = request.form.get("issued_date", "").strip()
        due_date_str = request.form.get("due_date", "").strip()
        demand_amount_str = request.form.get("demand_amount", "").strip()

        if not assessment_year:
            flash("Assessment Year is required.", "danger")
            return render_template("litigation/clients/upload_notice.html", client=client,
                                   ay_options=AY_OPTIONS, form=request.form)

        # Parse dates
        from datetime import datetime
        issued_date = None
        due_date = None
        demand_amount = None

        if issued_date_str:
            try:
                issued_date = datetime.strptime(issued_date_str, "%Y-%m-%d").date()
            except ValueError:
                pass
        if due_date_str:
            try:
                due_date = datetime.strptime(due_date_str, "%Y-%m-%d").date()
            except ValueError:
                pass
        if demand_amount_str:
            try:
                demand_amount = float(demand_amount_str.replace(",", ""))
            except ValueError:
                pass

        # Save file to correct folder
        client_folder = Path(client.folder_path)
        folder_service.ensure_ay_folders(client_folder, assessment_year)

        if "order" in notice_type.lower():
            dest_folder = folder_service.get_order_folder(client_folder, assessment_year)
        else:
            dest_folder = folder_service.get_notice_folder(client_folder, assessment_year)

        file_name = secure_filename(file.filename)
        dest_path = Path(dest_folder) / file_name

        # Handle duplicate filenames
        counter = 1
        while dest_path.exists():
            stem = Path(file_name).stem
            suffix = Path(file_name).suffix
            dest_path = Path(dest_folder) / f"{stem}_{counter}{suffix}"
            counter += 1

        file.save(str(dest_path))

        # Create Notice record
        notice = Notice(
            client_id=client.id,
            notice_type=notice_type,
            section=section,
            assessment_year=assessment_year,
            issued_date=issued_date,
            due_date=due_date,
            demand_amount=demand_amount,
            file_path=str(dest_path),
            file_name=dest_path.name,
        )
        db.session.add(notice)
        db.session.commit()

        # Auto-extract text and summarize in background
        app = current_app._get_current_object()
        notice_id = notice.id

        def _auto_process():
            with app.app_context():
                n = Notice.query.get(notice_id)
                if not n:
                    return
                try:
                    from litigation.services.notice_parser import extract_text
                    text = extract_text(n.file_path)
                    n.extracted_text = text
                    db.session.commit()

                    if text and len(text.strip()) > 50:
                        from litigation.services.ai_service import summarize_notice as ai_summarize
                        from litigation.services.document_generator import save_summary_docx
                        summary = ai_summarize(text, n)
                        n.summary = summary

                        c = n.client
                        from litigation.services.folder_service import get_ay_folder
                        ay_folder = get_ay_folder(Path(c.folder_path), n.assessment_year)
                        docx_path = save_summary_docx(summary, n, c, ay_folder)
                        n.summary_docx_path = str(docx_path)
                        n.is_processed = True
                        db.session.commit()
                except Exception as e:
                    import logging
                    logging.getLogger(__name__).exception("Auto-process failed: %s", e)

        thread = threading.Thread(target=_auto_process, daemon=True)
        thread.start()

        flash(f"Notice uploaded successfully. AI summarization started.", "success")
        return redirect(url_for("lit_notices.notice_detail", notice_id=notice.id))

    return render_template("litigation/clients/upload_notice.html", client=client,
                           ay_options=AY_OPTIONS, form={})


# ── BULK UPLOAD ───────────────────────────────────────────────────────────────

@clients_bp.route("/bulk-upload", methods=["GET", "POST"])
@login_required
def bulk_upload():
    results = None

    if request.method == "POST":
        f = request.files.get("csv_file")
        if not f or not f.filename.lower().endswith(".csv"):
            flash("Please upload a valid .csv file.", "danger")
            return render_template("litigation/clients/bulk_upload.html", results=None)

        # Save upload into a BytesIO buffer to get clean binary bytes
        buf = io.BytesIO()
        f.save(buf)
        buf.seek(0)
        raw = buf.read()

        raw_text = None
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                raw_text = raw.decode(enc)
                break
            except (UnicodeDecodeError, LookupError):
                continue
        if raw_text is None:
            flash("Could not read the CSV file. Try saving as UTF-8 CSV.", "danger")
            return render_template("litigation/clients/bulk_upload.html", results=None)
        stream = io.StringIO(raw_text, newline="")
        reader = csv.DictReader(stream)

        # Normalise header names (strip spaces, lowercase)
        if reader.fieldnames is None:
            flash("CSV file appears to be empty.", "danger")
            return render_template("litigation/clients/bulk_upload.html", results=None)

        rows_out = []
        added = skipped = errors = 0

        for line_num, row in enumerate(reader, start=2):
            # Normalise keys
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items()}

            name = row.get("name", "")
            pan  = row.get("pan", "").upper()

            if not name and not pan:
                continue  # skip blank rows silently

            # Validate
            if not name:
                rows_out.append({"line": line_num, "name": name, "pan": pan,
                                 "status": "error", "note": "Name is required"})
                errors += 1
                continue

            if not Client.validate_pan(pan):
                rows_out.append({"line": line_num, "name": name, "pan": pan,
                                 "status": "error", "note": "Invalid PAN format"})
                errors += 1
                continue

            if Client.query.filter_by(pan=pan).first():
                rows_out.append({"line": line_num, "name": name, "pan": pan,
                                 "status": "skipped", "note": "PAN already exists"})
                skipped += 1
                continue

            # Create folder + client
            try:
                client_folder = folder_service.create_client_folders(name, pan)

                portal_username = row.get("portal_username") or None
                portal_password = row.get("portal_password", "")
                portal_password_enc = None
                if portal_password:
                    try:
                        portal_password_enc = encryption_service.encrypt(portal_password)
                    except Exception:
                        pass

                client = Client(
                    name=name,
                    pan=pan,
                    folder_path=str(client_folder),
                    portal_username=portal_username,
                    portal_password_enc=portal_password_enc,
                )
                db.session.add(client)
                db.session.flush()   # get client.id without full commit

                rows_out.append({"line": line_num, "name": name, "pan": pan,
                                 "status": "added", "note": "Client created"})
                added += 1

            except Exception as e:
                db.session.rollback()
                rows_out.append({"line": line_num, "name": name, "pan": pan,
                                 "status": "error", "note": str(e)[:80]})
                errors += 1
                continue

        db.session.commit()

        results = {"added": added, "skipped": skipped, "errors": errors, "rows": rows_out}
        if added:
            flash(f"Import complete — {added} client(s) added.", "success")

    return render_template("litigation/clients/bulk_upload.html", results=results)


@clients_bp.route("/bulk-upload/sample.csv")
@login_required
def download_sample_csv():
    sample = (
        "name,pan,portal_username,portal_password\r\n"
        "Ramesh Kumar Sharma,ABCDE1234F,ABCDE1234F,MyPass@123\r\n"
        "Skynet Electronic Pvt Ltd,AAWCS6634F,AAWCS6634F,\r\n"
        "Ayub Ahmed Mohammed,AJKPM1223G,,\r\n"
    )
    return Response(
        sample,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=sample_clients.csv"}
    )


@clients_bp.route("/download-excel", methods=["POST"])
@login_required
def download_excel():
    from flask import send_file
    client_ids = request.form.getlist("client_ids")
    if not client_ids:
        flash("No clients selected.", "warning")
        return redirect(url_for("lit_clients.list_clients"))

    clients = Client.query.filter(Client.id.in_([int(i) for i in client_ids])).order_by(Client.name).all()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Clients"

    # Header style
    hdr_fill = PatternFill("solid", fgColor="1A3C6E")
    hdr_font = Font(bold=True, color="FFFFFF", size=11)
    hdr_align = Alignment(horizontal="center", vertical="center")
    thin = Side(style="thin", color="CCCCCC")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    headers = ["#", "Client Name", "PAN", "Portal Username", "Portal Password", "Status"]
    col_widths = [5, 35, 15, 22, 22, 12]

    for col, (hdr, w) in enumerate(zip(headers, col_widths), 1):
        cell = ws.cell(row=1, column=col, value=hdr)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = hdr_align
        cell.border = border
        ws.column_dimensions[get_column_letter(col)].width = w

    ws.row_dimensions[1].height = 22

    # Data rows
    row_fill_even = PatternFill("solid", fgColor="EEF2F7")
    data_align = Alignment(vertical="center")

    for idx, client in enumerate(clients, 1):
        row = idx + 1
        fill = row_fill_even if idx % 2 == 0 else PatternFill("solid", fgColor="FFFFFF")

        pwd = ""
        if client.portal_password_enc:
            try:
                pwd = encryption_service.decrypt(client.portal_password_enc)
            except Exception:
                pwd = "(decryption failed)"

        values = [
            idx,
            client.name,
            client.pan,
            client.portal_username or "",
            pwd,
            "Active" if client.is_active else "Inactive",
        ]
        for col, val in enumerate(values, 1):
            cell = ws.cell(row=row, column=col, value=val)
            cell.fill = fill
            cell.alignment = data_align
            cell.border = border
            if col == 5 and val:
                cell.font = Font(name="Courier New", size=10)

        ws.row_dimensions[row].height = 18

    # Freeze header
    ws.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    return send_file(
        buf,
        as_attachment=True,
        download_name="clients_credentials.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
