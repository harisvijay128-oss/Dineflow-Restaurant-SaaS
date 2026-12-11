import secrets

from flask import Response, flash, g, redirect, render_template, request, url_for

from app.blueprints.tables import tables_bp
from app.extensions import db
from app.models.table import DiningTable, TableSection
from app.models.user import RoleName
from app.services.qr_service import generate_qr_png_bytes
from app.services.tenant_service import get_scoped_or_404, role_required, tenant_required


@tables_bp.route("/")
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def index():
    rest = g.current_restaurant
    sections = (
        TableSection.query.filter_by(restaurant_id=rest.id)
        .order_by(TableSection.sort_order.asc(), TableSection.name.asc())
        .all()
    )
    tables = (
        DiningTable.query.filter_by(restaurant_id=rest.id)
        .order_by(DiningTable.section_id.asc(), DiningTable.table_number.asc())
        .all()
    )
    return render_template(
        "restaurant/tables.html", restaurant=rest, sections=sections, tables=tables
    )


@tables_bp.route("/sections", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def create_section():
    rest = g.current_restaurant
    name = (request.form.get("name") or "").strip()
    if not name:
        flash("Section name is required.", "error")
        return redirect(url_for("tables.index"))

    if TableSection.query.filter_by(restaurant_id=rest.id, name=name).first():
        flash(f"Section '{name}' already exists.", "warning")
        return redirect(url_for("tables.index"))

    db.session.add(TableSection(restaurant_id=rest.id, name=name))
    db.session.commit()
    flash(f"Section '{name}' created.", "success")
    return redirect(url_for("tables.index"))


@tables_bp.route("/create", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def create_table():
    rest = g.current_restaurant
    table_number = (request.form.get("table_number") or "").strip().upper()
    capacity = request.form.get("capacity", type=int)
    section_id = request.form.get("section_id", type=int) or None
    table_type = (request.form.get("table_type") or "STANDARD").upper()

    if not table_number or not capacity or capacity < 1:
        flash("Table number and positive seating capacity are required.", "error")
        return redirect(url_for("tables.index"))

    if section_id:
        get_scoped_or_404(TableSection, section_id, rest.id)

    if DiningTable.query.filter_by(restaurant_id=rest.id, table_number=table_number).first():
        flash(f"Table '{table_number}' already exists.", "warning")
        return redirect(url_for("tables.index"))

    if table_type not in {"STANDARD", "BOOTH", "WINDOW", "OUTDOOR", "PRIVATE"}:
        table_type = "STANDARD"

    table = DiningTable(
        restaurant_id=rest.id,
        section_id=section_id,
        table_number=table_number,
        capacity=capacity,
        table_type=table_type,
        qr_token=secrets.token_urlsafe(16),
    )
    db.session.add(table)
    db.session.commit()
    flash(f"Table {table_number} ({capacity} seats) added.", "success")
    return redirect(url_for("tables.index"))


@tables_bp.route("/<int:table_id>/status", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def update_status(table_id: int):
    table = get_scoped_or_404(DiningTable, table_id, g.current_restaurant.id)
    new_status = (request.form.get("status") or "").upper()
    if new_status not in {"AVAILABLE", "OCCUPIED", "CLEANING", "INACTIVE"}:
        flash("Invalid table status.", "error")
        return redirect(url_for("tables.index"))

    table.operational_status = new_status
    table.is_active = new_status != "INACTIVE"
    db.session.commit()
    flash(f"Table {table.table_number} set to {new_status}.", "info")
    return redirect(url_for("tables.index"))


@tables_bp.route("/<int:table_id>/qr")
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def table_qr(table_id: int):
    table = get_scoped_or_404(DiningTable, table_id, g.current_restaurant.id)
    payload = f"dineflow://table/{table.qr_token}"
    png = generate_qr_png_bytes(payload)
    return Response(png, mimetype="image/png")
