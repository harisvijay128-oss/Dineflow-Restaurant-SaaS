from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.blueprints.auth import auth_bp
from app.extensions import db, limiter
from app.forms.auth_forms import CustomerRegisterForm, LoginForm, OwnerRegisterForm
from app.models.user import RoleName, User
from app.services.auth_service import log_audit, register_customer, register_owner


def _redirect_for_role(user: User):
    if user.has_role(RoleName.SUPER_ADMIN):
        return redirect(url_for("admin.dashboard"))
    if user.has_role(RoleName.RESTAURANT_OWNER):
        return redirect(url_for("restaurant.dashboard"))
    return redirect(url_for("main.index"))


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("15 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return _redirect_for_role(current_user)

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.strip().lower()).first()
        if not user or not user.check_password(form.password.data):
            flash("Invalid email or password.", "error")
            return render_template("auth/login.html", form=form), 401
        if not user.is_active:
            flash("Your account has been suspended. Please contact support.", "error")
            return render_template("auth/login.html", form=form), 403

        login_user(user, remember=form.remember.data)
        log_audit("USER_LOGIN", user_id=user.id, entity_type="User", entity_id=user.id)
        db.session.commit()
        flash(f"Welcome back, {user.full_name}.", "success")

        next_page = request.args.get("next")
        if next_page and next_page.startswith("/"):
            return redirect(next_page)
        return _redirect_for_role(user)

    return render_template("auth/login.html", form=form)


@auth_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = CustomerRegisterForm()
    if form.validate_on_submit():
        user = register_customer(
            full_name=form.full_name.data,
            email=form.email.data,
            password=form.password.data,
            phone=form.phone.data,
        )
        login_user(user)
        flash("Account created successfully. Welcome to DineFlow!", "success")
        return redirect(url_for("main.index"))

    return render_template("auth/register_customer.html", form=form)


@auth_bp.route("/register-restaurant", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def register_restaurant():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = OwnerRegisterForm()
    if form.validate_on_submit():
        user, restaurant = register_owner(
            full_name=form.full_name.data,
            email=form.email.data,
            password=form.password.data,
            phone=form.phone.data,
            restaurant_name=form.restaurant_name.data,
            city=form.city.data,
            address=form.address.data,
        )
        login_user(user)
        flash(
            f"{restaurant.name} submitted for approval. Super Admin will review your listing.",
            "info",
        )
        return redirect(url_for("main.index"))

    return render_template("auth/register_owner.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    log_audit("USER_LOGOUT", user_id=current_user.id, entity_type="User", entity_id=current_user.id)
    db.session.commit()
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.index"))
