# Beyond the Riff — Full Stack Store

A responsive men's rock & metal T-shirt storefront with a Flask backend, PostgreSQL database, shopping cart, checkout, stock tracking and protected admin dashboard.

## Stack
- Python / Flask
- Flask-SQLAlchemy
- PostgreSQL (SQLite fallback for local development)
- Flask-Login admin authentication
- Server-rendered HTML, CSS and vanilla JavaScript

## Run locally
1. Install Python 3.10+.
2. Create and activate a virtual environment.
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Set environment variables (PowerShell example):
   ```powershell
   $env:SECRET_KEY="a-long-random-secret"
   $env:ADMIN_USERNAME="admin"
   $env:ADMIN_PASSWORD="choose-a-strong-password"
   ```
   On macOS/Linux use `export NAME=value`.
5. Start:
   ```bash
   python app.py
   ```
6. Open `http://127.0.0.1:5000`.

The app creates its tables and four demo products automatically on first start. It creates the admin user only when `ADMIN_PASSWORD` is set and that username does not already exist.

## Deploy to EthioDeploy
1. Push this entire project folder to your GitHub repository.
2. In EthioDeploy create a **Web Service** connected to that repository.
3. Choose **Nixpacks** if asked for a build method.
4. Build command:
   ```bash
   pip install -r requirements.txt
   ```
5. Start command:
   ```bash
   gunicorn app:app
   ```
6. Add a PostgreSQL database in EthioDeploy (or use its PostgreSQL service) and copy its connection URL into the web service environment variable `DATABASE_URL`.
7. Add these environment variables to the web service:
   - `SECRET_KEY`: a long random secret (do not use the example value).
   - `ADMIN_USERNAME`: your chosen admin username.
   - `ADMIN_PASSWORD`: a strong admin password.
   - `DATABASE_URL`: PostgreSQL connection URL supplied by EthioDeploy.
   - `COOKIE_SECURE`: `true` when the site is served over HTTPS.
8. Deploy. Check `/health` — it should return `{"status":"ok","database":"connected"}`.
9. Open `/admin/login` and sign in using the admin credentials you configured.

**Important:** Do not commit your real `.env` file or passwords to GitHub. Configure secrets in EthioDeploy's environment-variable settings. The app uses PostgreSQL when `DATABASE_URL` is supplied. SQLite is only a local fallback and is not recommended for hosted deployments with ephemeral disks.

## Store features
- Public storefront and product detail pages
- Category filters
- Size selection and stock-aware cart
- Checkout form (cash on delivery / manual order workflow)
- Order creation and automatic stock deduction
- Admin dashboard
- Product create/edit/delete and active/inactive visibility
- Order listing, details and status updates
- Health endpoint at `/health`

## Admin routes
- `/admin/login`
- `/admin`
- `/admin/products`
- `/admin/orders`

## Before taking real orders
- Add your official product photos and verify prices, descriptions, size availability and stock from the admin panel.
- Set a strong admin password and secret key.
- Configure a real privacy/returns/shipping policy and contact details.
- This starter uses cash on delivery/manual order processing. It does **not** charge cards or connect a payment gateway, shipping carrier, WhatsApp or email notifications.
- For a production launch, add database migrations and configure automated database backups.
hero-frontman-press.jpg
