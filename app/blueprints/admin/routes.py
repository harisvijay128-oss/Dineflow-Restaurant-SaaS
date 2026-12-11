from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.blueprints.admin import admin_bp
from app.extensions import db
from app.models.restaurant import Restaurant
from app.models.user import AuditLog, RoleName, User
from app.services.auth_service import log_audit
from app.services.tenant_service import role_required


@admin_bp.route("/")
@role_required(RoleName.SUPER_ADMIN)
def dashboard():
    stats = {
        "total_restaurants": Restaurant.query.count(),
        "pending_approvals": Restaurant.query.filter_by(approval_status="PENDING").count(),
        "approved_restaurants": Restaurant.query.filter_by(approval_status="APPROVED").count(),
        "total_users": User.query.count(),
    }
    pending = (
        Restaurant.query.filter_by(approval_status="PENDING")
        .order_by(Restaurant.created_at.desc())
        .all()
    )
    recent_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(10).all()
    return render_template(
        "admin/dashboard.html", stats=stats, pending=pending, recent_logs=recent_logs
    )


@admin_bp.route("/restaurants")
@role_required(RoleName.SUPER_ADMIN)
def restaurants():
    status_filter = request.args.get("status", "").upper()
    query = Restaurant.query
    if status_filter in {"PENDING", "APPROVED", "REJECTED", "SUSPENDED"}:
        query = query.filter_by(approval_status=status_filter)
    items = query.order_by(Restaurant.created_at.desc()).all()
    return render_template(
        "admin/restaurants.html", restaurants=items, status_filter=status_filter
    )


@admin_bp.route("/restaurants/<int:restaurant_id>/status", methods=["POST"])
@role_required(RoleName.SUPER_ADMIN)
def update_restaurant_status(restaurant_id: int):
    restaurant = db.session.get(Restaurant, restaurant_id)
    if not restaurant:
        abort(404)

    new_status = (request.form.get("status") or "").upper()
    if new_status not in {"APPROVED", "REJECTED", "SUSPENDED", "PENDING"}:
        flash("Invalid status value.", "error")
        return redirect(url_for("admin.restaurants"))

    old_status = restaurant.approval_status
    restaurant.approval_status = new_status
    log_audit(
        f"RESTAURANT_{new_status}",
        user_id=current_user.id,
        restaurant_id=restaurant.id,
        entity_type="Restaurant",
        entity_id=restaurant.id,
        metadata={"from": old_status, "to": new_status},
    )
    db.session.commit()
    flash(f"{restaurant.name} marked as {new_status}.", "success")
    return redirect(request.referrer or url_for("admin.restaurants"))


@admin_bp.route("/users")
@role_required(RoleName.SUPER_ADMIN)
def users():
    items = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=items)


@admin_bp.route("/users/<int:user_id>/toggle-active", methods=["POST"])
@role_required(RoleName.SUPER_ADMIN)
def toggle_user_active(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    if user.id == current_user.id:
        flash("You cannot suspend your own Super Admin account.", "warning")
        return redirect(url_for("admin.users"))
    user.is_active = not user.is_active
    log_audit(
        "USER_ACTIVATED" if user.is_active else "USER_SUSPENDED",
        user_id=current_user.id,
        entity_type="User",
        entity_id=user.id,
    )
    db.session.commit()
    flash(f"{user.full_name} {'activated' if user.is_active else 'suspended'}.", "info")
    return redirect(url_for("admin.users"))


@admin_bp.route("/moderation")
@role_required(RoleName.SUPER_ADMIN)
def moderation():
    from app.models.review import Review

    items = Review.query.order_by(Review.is_reported.desc(), Review.created_at.desc()).all()
    return render_template("admin/moderation.html", reviews=items)


@admin_bp.route("/moderation/<int:review_id>/status", methods=["POST"])
@role_required(RoleName.SUPER_ADMIN)
def update_review_status(review_id: int):
    from app.models.review import Review

    rv = db.session.get(Review, review_id)
    if not rv:
        abort(404)
    new_status = (request.form.get("status") or "").upper()
    if new_status not in {"VISIBLE", "HIDDEN", "FLAGGED"}:
        flash("Invalid moderation status.", "error")
        return redirect(url_for("admin.moderation"))
    rv.moderation_status = new_status
    rv.is_reported = new_status == "FLAGGED"
    log_audit(
        f"REVIEW_{new_status}",
        user_id=current_user.id,
        restaurant_id=rv.restaurant_id,
        entity_type="Review",
        entity_id=rv.id,
    )
    db.session.commit()
    flash(f"Review #{rv.id} marked {new_status}.", "success")
    return redirect(url_for("admin.moderation"))
