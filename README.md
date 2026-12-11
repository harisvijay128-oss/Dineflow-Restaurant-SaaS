# DineFlow – Smart Multi-Restaurant Management, Table Reservation & Online Food Ordering Platform

DineFlow is a modular, multi-tenant **Python Flask + MySQL 8** SaaS web application styled with a custom **60:30:10 minimalist design system** (`#FAF9F6` Warm Ivory, `#173D32` Deep Forest Green, `#D99A45` Warm Amber, `Manrope` + `Inter`).

## Key Modules Implemented
- **Authentication, RBAC & Multi-Tenant Isolation** (`SUPER_ADMIN`, `RESTAURANT_OWNER`, `CUSTOMER`, optional staff roles)
- **Super Admin Dashboard** (`/admin`) — restaurant approval queue, suspend/reject, audit logs
- **Restaurant Management** (`/owner`) — profile, reservation rules, tax/delivery config, Leaflet + OpenStreetMap location pin, operating hours
- **Menu Management** (`/owner/menu`) — categories, dishes, veg/non-veg, offer prices, featured & availability toggles
- **Tables, Floor Plan & QR** (`/owner/tables`) — sections, seating capacities, status board, PNG QR code generator
- **Smart Reservation Engine** (`/restaurants`, `/r/<slug>/reserve`, `/reservations/my`, `/owner/reservations`) — specific & best-fit auto-allocation, operating hours & closed holiday checks, buffer-aware overlap detection, temporary holds, `SELECT ... FOR UPDATE` row locking, QR tickets & scoped Flask-SocketIO updates
- **Online Food Ordering & Razorpay Payments** (`/r/<slug>/order`, `/order/qr/<token>`, `/orders/my`, `/owner/orders`, `/api/payments/*`) — server-side totals, dine-in QR/takeaway/delivery, HMAC-SHA256 signature verification & idempotent webhooks
- **Reviews, NLP Sentiment & Hybrid Recommendations** (`app/ml/`) — TF-IDF + LogisticRegression trainer/evaluator, transparent lexicon baseline fallback, content-based + collaborative hybrid recommender with cold-start fallback
- **Owner Analytics Dashboard** (`/owner/analytics`) — real SQLAlchemy KPIs & Chart.js visualizations
- **Deployment Configs** (`deploy/gunicorn.conf.py`, `deploy/nginx.conf`)

## Quick Start (Local Development)

1. Copy environment template and configure values (optional for SQLite dev fallback; required for MySQL 8 & Razorpay):
   ```powershell
   copy .env.example .env
   ```
2. Install dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. Seed demo data (Super Admin, Customer, Approved Restaurant with tables & hours):
   ```powershell
   python scripts/seed_db.py
   ```
4. Run the application:
   ```powershell
   python run.py
   ```
   Open `http://127.0.0.1:5000`

### Demo Seed Accounts (Local Dev Only)
- **Super Admin:** `admin@dineflow.com` / `Admin@12345`
- **Restaurant Owner:** `owner1@dineflow.com` / `Owner@123`
- **Customer:** `customer@dineflow.com` / `Customer@123`

## Running Tests
```powershell
python -m pytest -v
```

## Training the Sentiment Model (Real Labeled CSV)
Provide a CSV with `text,label` (`POSITIVE`, `NEUTRAL`, `NEGATIVE`):
```powershell
python app/ml/train_sentiment.py --csv path/to/reviews.csv
```
Outputs accuracy, macro F1, classification report, and saves `app/ml/artifacts/sentiment_model.joblib`.
