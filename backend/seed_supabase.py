
import getpass
import os
import secrets
import sys
from pathlib import Path

from sqlalchemy.engine import URL

# Add backend directory to Python path
BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

print("\n=== Arogya AI - Supabase Database Setup ===")

# Collect credentials interactively
db_password = getpass.getpass("Supabase database password: ")
admin_email = input("Enter your admin email: ").strip().lower()
admin_name = input("Enter your admin name: ").strip()
admin_password = getpass.getpass("Create your admin password: ")
confirm_password = getpass.getpass("Confirm admin password: ")

# Validate inputs
if not db_password or not admin_email or "@" not in admin_email:
    raise SystemExit("Please enter valid database credentials and admin email.")

if not admin_name:
    raise SystemExit("Admin name cannot be empty.")

if len(admin_password) < 12:
    raise SystemExit("Admin password must contain at least 12 characters.")

if admin_password != confirm_password:
    raise SystemExit("Admin passwords do not match.")

# Build a safely encoded PostgreSQL connection URL
database_url = URL.create(
    "postgresql+psycopg",
    username="postgres.klepxzoowqmthbeqojwc",
    password=db_password,
    host="aws-1-ap-south-1.pooler.supabase.com",
    port=5432,
    database="postgres",
    query={"sslmode": "require"},
)

os.environ["DATABASE_URL"] = database_url.render_as_string(
    hide_password=False
)
os.environ["SECRET_KEY"] = secrets.token_hex(32)

# Import the application after configuring environment variables
from app import create_app
from app.seed import seed_database
from app.models import Disease, Language, User

application = create_app(
    config_name="development",
    auto_seed=False,
)

with application.app_context():

    # Avoid accidentally reusing an existing account
    existing_user = User.query.filter_by(email=admin_email).first()

    if existing_user:
        raise SystemExit(
            "This email already exists. Use a different admin email."
        )

    print("\nPopulating Supabase database...")

    result = seed_database(
        admin_email=admin_email,
        admin_name=admin_name,
        admin_password=admin_password,
        print_credentials=False,
    )

    admin = User.query.filter_by(email=admin_email).first()

    if not admin or admin.role != "admin":
        raise RuntimeError("Admin account verification failed.")

    print("\n=== AROGYA AI DATABASE SETUP COMPLETE ===")
    print("Seed results:", result)
    print("Languages:", Language.query.count())
    print("Diseases:", Disease.query.count())
    print("Admin account created:", admin.email)

print("\nSupabase database populated successfully!")
