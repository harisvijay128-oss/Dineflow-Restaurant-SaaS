"""Seed roles, demo Super Admin, demo Restaurant Owners, approved restaurants, and customer."""
import os
import sys
from datetime import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.extensions import db
from app.models.restaurant import Restaurant, RestaurantOperatingHours
from app.models.table import DiningTable, TableSection
from app.models.user import CustomerProfile, RoleName, User
from app.services.auth_service import ensure_roles


def seed():
    app = create_app(os.getenv("FLASK_ENV", "development"))
    with app.app_context():
        db.create_all()
        roles = ensure_roles()

        # Super Admin (uses env password or dev default — never hardcode real prod credentials)
        admin_email = os.getenv("SEED_ADMIN_EMAIL", "admin@dineflow.com")
        if not User.query.filter_by(email=admin_email).first():
            admin = User(
                role_id=roles[RoleName.SUPER_ADMIN].id,
                full_name="DineFlow Super Admin",
                email=admin_email,
                is_active=True,
                is_verified=True,
            )
            admin.set_password(os.getenv("SEED_ADMIN_PASSWORD", "Admin@12345"))
            db.session.add(admin)

        # Demo Customer
        cust_email = "customer@dineflow.com"
        if not User.query.filter_by(email=cust_email).first():
            cust = User(
                role_id=roles[RoleName.CUSTOMER].id,
                full_name="Arjun Kumar",
                email=cust_email,
                phone="+919876500001",
                is_active=True,
                is_verified=True,
            )
            cust.set_password("Customer@123")
            db.session.add(cust)
            db.session.flush()
            db.session.add(CustomerProfile(user_id=cust.id, dietary_preference="ANY", city="Chennai"))

        # Demo Restaurant 1
        owner_email = "owner1@dineflow.com"
        if not User.query.filter_by(email=owner_email).first():
            owner = User(
                role_id=roles[RoleName.RESTAURANT_OWNER].id,
                full_name="Meera Nair",
                email=owner_email,
                phone="+919876500002",
                is_active=True,
                is_verified=True,
            )
            owner.set_password("Owner@123")
            db.session.add(owner)
            db.session.flush()

            rest = Restaurant(
                owner_id=owner.id,
                name="Sage & Ember Bistro",
                slug="sage-and-ember-bistro",
                description="Modern coastal kitchen with wood-fired classics and seasonal plates.",
                address="14 Khader Nawaz Khan Road, Nungambakkam",
                city="Chennai",
                state="Tamil Nadu",
                phone="+914428330011",
                email="hello@sageember.com",
                cuisine_tags=["Coastal", "Continental", "South Indian"],
                latitude=13.0604,
                longitude=80.2496,
                approval_status="APPROVED",
                avg_rating=4.6,
                total_reviews=18,
            )
            db.session.add(rest)
            db.session.flush()

            for day in range(7):
                db.session.add(
                    RestaurantOperatingHours(
                        restaurant_id=rest.id,
                        day_of_week=day,
                        open_time=time(11, 0),
                        close_time=time(23, 0),
                        is_closed=False,
                    )
                )

            indoor = TableSection(restaurant_id=rest.id, name="Indoor Dining", sort_order=1)
            db.session.add(indoor)
            db.session.flush()

            for idx, cap in enumerate([2, 2, 4, 4, 6, 8], start=1):
                db.session.add(
                    DiningTable(
                        restaurant_id=rest.id,
                        section_id=indoor.id,
                        table_number=f"T{idx}",
                        capacity=cap,
                        table_type="STANDARD",
                        qr_token=f"sage-t{idx}-qr-token",
                    )
                )

        # Ensure demo menu exists for Sage & Ember Bistro
        sage = Restaurant.query.filter_by(slug="sage-and-ember-bistro").first()
        if sage:
            from app.models.menu import FoodCategory, MenuItem

            if FoodCategory.query.filter_by(restaurant_id=sage.id).count() == 0:
                starters = FoodCategory(restaurant_id=sage.id, name="Starters", sort_order=1)
                mains = FoodCategory(restaurant_id=sage.id, name="Mains", sort_order=2)
                drinks = FoodCategory(restaurant_id=sage.id, name="Beverages", sort_order=3)
                db.session.add_all([starters, mains, drinks])
                db.session.flush()
                db.session.add_all(
                    [
                        MenuItem(
                            restaurant_id=sage.id,
                            category_id=starters.id,
                            name="Crispy Lotus Stem",
                            description="Honey-chilli glazed lotus stem with toasted sesame.",
                            price=290.00,
                            veg_type="VEG",
                            cuisine="Coastal",
                            is_featured=True,
                        ),
                        MenuItem(
                            restaurant_id=sage.id,
                            category_id=starters.id,
                            name="Malabar Pepper Prawns",
                            description="Flash-seared tiger prawns tossed in crushed black pepper.",
                            price=460.00,
                            veg_type="NON_VEG",
                            cuisine="Coastal",
                            is_featured=True,
                        ),
                        MenuItem(
                            restaurant_id=sage.id,
                            category_id=mains.id,
                            name="Wood-Fired Veg Flatbread",
                            description="Charred sourdough topped with roasted peppers and basil.",
                            price=380.00,
                            discount_price=330.00,
                            veg_type="VEG",
                            cuisine="Continental",
                        ),
                        MenuItem(
                            restaurant_id=sage.id,
                            category_id=mains.id,
                            name="Coastal Fish Curry & Appam",
                            description="Slow-simmered coconut gravy served with lacy hoppers.",
                            price=520.00,
                            veg_type="NON_VEG",
                            cuisine="South Indian",
                            is_featured=True,
                        ),
                        MenuItem(
                            restaurant_id=sage.id,
                            category_id=drinks.id,
                            name="Spiced Kokum Cooler",
                            description="Refreshing tangy coastal spritzer with fresh mint.",
                            price=160.00,
                            veg_type="VEGAN",
                            cuisine="Coastal",
                        ),
                    ]
                )

        # Demo Restaurant 2 (for Map Discovery & Recommendations)
        owner2_email = "owner2@dineflow.com"
        if not User.query.filter_by(email=owner2_email).first():
            owner2 = User(
                role_id=roles[RoleName.RESTAURANT_OWNER].id,
                full_name="Karthik Raj",
                email=owner2_email,
                phone="+919876500003",
                is_active=True,
                is_verified=True,
            )
            owner2.set_password("Owner@123")
            db.session.add(owner2)
            db.session.flush()

            rest2 = Restaurant(
                owner_id=owner2.id,
                name="Malabar Courtyard",
                slug="malabar-courtyard",
                description="Heirloom Kerala dishes, filter coffee, and breezy courtyard seating.",
                address="28 Boat Club Road, RA Puram",
                city="Chennai",
                state="Tamil Nadu",
                phone="+914424330022",
                email="hello@malabarcourtyard.com",
                cuisine_tags=["Kerala", "South Indian", "Seafood"],
                latitude=13.0285,
                longitude=80.2518,
                approval_status="APPROVED",
                avg_rating=4.5,
                total_reviews=12,
            )
            db.session.add(rest2)
            db.session.flush()

            for day in range(7):
                db.session.add(
                    RestaurantOperatingHours(
                        restaurant_id=rest2.id,
                        day_of_week=day,
                        open_time=time(10, 30),
                        close_time=time(22, 30),
                        is_closed=False,
                    )
                )

            patio = TableSection(restaurant_id=rest2.id, name="Courtyard Patio", sort_order=1)
            db.session.add(patio)
            db.session.flush()
            for idx, cap in enumerate([2, 4, 4, 6], start=1):
                db.session.add(
                    DiningTable(
                        restaurant_id=rest2.id,
                        section_id=patio.id,
                        table_number=f"C{idx}",
                        capacity=cap,
                        table_type="OUTDOOR",
                        qr_token=f"malabar-c{idx}-qr-token",
                    )
                )

            from app.models.menu import FoodCategory, MenuItem

            k_cat = FoodCategory(restaurant_id=rest2.id, name="Signature Dishes", sort_order=1)
            db.session.add(k_cat)
            db.session.flush()
            db.session.add_all(
                [
                    MenuItem(
                        restaurant_id=rest2.id,
                        category_id=k_cat.id,
                        name="Malabar Veg Stew",
                        description="Creamy cardamom coconut stew with crisp appam.",
                        price=310.00,
                        veg_type="VEG",
                        cuisine="Kerala",
                        is_featured=True,
                    ),
                    MenuItem(
                        restaurant_id=rest2.id,
                        category_id=k_cat.id,
                        name="Karimeen Pollichathu",
                        description="Banana-leaf wrapped pearl spot fish seared in masala.",
                        price=590.00,
                        veg_type="NON_VEG",
                        cuisine="Kerala",
                        is_featured=True,
                    ),
                ]
            )

        db.session.commit()
        print("DineFlow seed completed successfully.")


if __name__ == "__main__":
    seed()
