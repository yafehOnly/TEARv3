import hashlib
import hmac
import os
import shutil
import sqlite3
import sys


def _is_dir_writable(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".tear_write_test")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def _resolve_dirs() -> tuple[str, str]:
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        bundle_dir = getattr(sys, "_MEIPASS", exe_dir)
        if _is_dir_writable(exe_dir):
            return exe_dir, bundle_dir
        app_data = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(app_data, "TEAR"), bundle_dir
    src_dir = os.path.dirname(os.path.abspath(__file__))
    return src_dir, src_dir


BASE_DIR, BUNDLE_DIR = _resolve_dirs()
DB_NAME = os.path.join(BASE_DIR, "tear.db")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
VEHICLE_PHOTOS_DIR = os.path.join(ASSETS_DIR, "vehicle_photos")
INVOICES_DIR = os.path.join(BASE_DIR, "invoices")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")

_PBKDF2_PREFIX = "pbkdf2_sha256"
_PBKDF2_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    """Hash a password with a random 16-byte salt using PBKDF2-HMAC-SHA256."""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"{_PBKDF2_PREFIX}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> tuple[bool, bool]:
    """Verify password against stored hash. Returns (is_valid, needs_rehash)."""
    if not stored_hash:
        return False, False

    if stored_hash.startswith(f"{_PBKDF2_PREFIX}$"):
        parts = stored_hash.split("$")
        if len(parts) != 3:
            return False, False
        _, salt_hex, hash_hex = parts
        try:
            salt = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(hash_hex)
        except ValueError:
            return False, False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
        return hmac.compare_digest(dk, expected), False

    # Legacy unsalted SHA-256 support with transparent upgrade flag
    legacy_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
    is_valid = hmac.compare_digest(legacy_hash, stored_hash)
    return is_valid, is_valid


def format_db_error(ex: Exception) -> str:
    """Translate raw SQLite exceptions into user-friendly Spanish messages."""
    msg = str(ex)
    if "FOREIGN KEY constraint failed" in msg:
        return "No se puede eliminar o modificar este registro porque está vinculado a otros datos del sistema."
    if "UNIQUE constraint failed: clients.phone" in msg:
        return "Ya existe un cliente registrado con ese número de teléfono."
    if "UNIQUE constraint failed: vehicles.plate" in msg:
        return "Ya existe un vehículo registrado con esa placa."
    if "UNIQUE constraint failed: users.username" in msg:
        return "Ese nombre de usuario ya está en uso."
    if "idx_technicians_user_id" in msg or "UNIQUE constraint failed: technicians.user_id" in msg:
        return "Ese usuario del sistema ya está vinculado a otro técnico."
    if "UNIQUE constraint failed" in msg:
        return "Ya existe un registro con ese dato único."
    return f"Error de base de datos: {msg}"


def get_db_connection():
    conn = sqlite3.connect(DB_NAME, check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _bootstrap_frozen_data():
    """Copy bundled initial DB and assets on first launch when running as a frozen .exe."""
    if not getattr(sys, "frozen", False):
        return
    os.makedirs(BASE_DIR, exist_ok=True)
    bundled_db = os.path.join(BUNDLE_DIR, "tear.db")
    if not os.path.exists(DB_NAME) and os.path.exists(bundled_db):
        shutil.copy2(bundled_db, DB_NAME)

    bundled_assets = os.path.join(BUNDLE_DIR, "assets")
    if os.path.exists(bundled_assets):
        shutil.copytree(bundled_assets, ASSETS_DIR, dirs_exist_ok=True)

    bundled_invoices = os.path.join(BUNDLE_DIR, "invoices")
    if os.path.exists(bundled_invoices):
        shutil.copytree(bundled_invoices, INVOICES_DIR, dirs_exist_ok=True)


def init_db():
    _bootstrap_frozen_data()
    os.makedirs(VEHICLE_PHOTOS_DIR, exist_ok=True)
    os.makedirs(INVOICES_DIR, exist_ok=True)
    os.makedirs(REPORTS_DIR, exist_ok=True)

    conn = get_db_connection()
    cursor = conn.cursor()

    # Enable Write-Ahead Logging for better concurrency
    cursor.execute("PRAGMA journal_mode=WAL;")

    # Users (Admins and Technicians)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL, -- 'admin' or 'technician'
        full_name TEXT NOT NULL
    )
    ''')

    # Clients
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS clients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        first_name TEXT NOT NULL,
        last_name TEXT NOT NULL,
        phone TEXT UNIQUE NOT NULL,
        address TEXT
    )
    ''')

    # Vehicles
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS vehicles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client_id INTEGER NOT NULL,
        brand TEXT NOT NULL,
        model TEXT NOT NULL,
        year INTEGER NOT NULL,
        plate TEXT UNIQUE NOT NULL,
        details TEXT,
        FOREIGN KEY (client_id) REFERENCES clients (id)
    )
    ''')

    # Services
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS services (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        description TEXT,
        price REAL NOT NULL
    )
    ''')

    # Parts (Refacciones)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS parts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        stock INTEGER DEFAULT 0,
        base_price REAL NOT NULL
    )
    ''')

    # Technicians (Employees linked to Users)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS technicians (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        first_name TEXT NOT NULL,
        last_name TEXT NOT NULL,
        phone TEXT NOT NULL,
        user_id INTEGER UNIQUE,
        FOREIGN KEY (user_id) REFERENCES users (id)
    )
    ''')

    # Tools
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS tools (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        description TEXT,
        quantity INTEGER DEFAULT 1
    )
    ''')

    # Repairs
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS repairs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        vehicle_id INTEGER NOT NULL,
        technician_id INTEGER NOT NULL,
        status TEXT NOT NULL, -- 'En Proceso', 'Completada', 'Cancelada'
        general_details TEXT,
        start_date TEXT,
        end_date TEXT,
        total_cost REAL DEFAULT 0,
        FOREIGN KEY (vehicle_id) REFERENCES vehicles (id),
        FOREIGN KEY (technician_id) REFERENCES technicians (id)
    )
    ''')

    # Repair Services (Many-to-Many)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS repair_services (
        repair_id INTEGER NOT NULL,
        service_id INTEGER NOT NULL,
        price_at_moment REAL NOT NULL,
        FOREIGN KEY (repair_id) REFERENCES repairs (id),
        FOREIGN KEY (service_id) REFERENCES services (id)
    )
    ''')

    # Repair Parts (Many-to-Many)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS repair_parts (
        repair_id INTEGER NOT NULL,
        part_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        price_at_moment REAL NOT NULL,
        FOREIGN KEY (repair_id) REFERENCES repairs (id),
        FOREIGN KEY (part_id) REFERENCES parts (id)
    )
    ''')

    # Invoices
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        repair_id INTEGER NOT NULL,
        issue_date TEXT NOT NULL,
        total_amount REAL NOT NULL,
        pdf_path TEXT,
        issued_by_user_id INTEGER,
        attended_by TEXT,
        FOREIGN KEY (repair_id) REFERENCES repairs (id),
        FOREIGN KEY (issued_by_user_id) REFERENCES users (id)
    )
    ''')

    # Transactions (Income/Expenses)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT NOT NULL, -- 'Income' or 'Expense'
        amount REAL NOT NULL,
        description TEXT,
        date TEXT NOT NULL,
        related_repair_id INTEGER,
        FOREIGN KEY (related_repair_id) REFERENCES repairs (id)
    )
    ''')

    # Repair Expenses (Extra costs like towing, etc.)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS repair_expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        repair_id INTEGER NOT NULL,
        description TEXT NOT NULL,
        amount REAL NOT NULL,
        FOREIGN KEY (repair_id) REFERENCES repairs (id)
    )
    ''')

    # General Expenses
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        amount REAL NOT NULL,
        period_type TEXT NOT NULL, -- 'Semanal', 'Mensual', 'Único'
        date TEXT NOT NULL,
        description TEXT
    )
    ''')

    # Seed default admin user if not exists
    cursor.execute("SELECT id FROM users WHERE username = 'admin'")
    if not cursor.fetchone():
        cursor.execute(
            "INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)",
            ("admin", hash_password("admin123"), "admin", "Administrador Principal"),
        )

    # Migration: Add photo_path to vehicles if not exists
    try:
        cursor.execute("ALTER TABLE vehicles ADD COLUMN photo_path TEXT")
    except sqlite3.OperationalError:
        pass  # Column already exists

    # Migration: Link technicians to users
    try:
        cursor.execute("ALTER TABLE technicians ADD COLUMN user_id INTEGER REFERENCES users (id)")
    except sqlite3.OperationalError:
        pass  # Column already exists
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_technicians_user_id ON technicians(user_id)")

    # Auto-link existing unlinked technicians to matching users by full_name
    cursor.execute("SELECT id, first_name, last_name FROM technicians WHERE user_id IS NULL")
    for tech in cursor.fetchall():
        tech_full_name = f"{tech['first_name']} {tech['last_name']}".strip().lower()
        cursor.execute(
            """
            SELECT id FROM users
            WHERE LOWER(TRIM(full_name)) = ?
              AND id NOT IN (SELECT user_id FROM technicians WHERE user_id IS NOT NULL)
            LIMIT 1
            """,
            (tech_full_name,),
        )
        matched_user = cursor.fetchone()
        if matched_user:
            cursor.execute("UPDATE technicians SET user_id = ? WHERE id = ?", (matched_user["id"], tech["id"]))

    # Migration: Add issued_by_user_id and attended_by to invoices
    try:
        cursor.execute("ALTER TABLE invoices ADD COLUMN issued_by_user_id INTEGER REFERENCES users (id)")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE invoices ADD COLUMN attended_by TEXT")
    except sqlite3.OperationalError:
        pass

    # Create vehicle_history table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS vehicle_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        vehicle_id INTEGER NOT NULL,
        description TEXT,
        photo_path TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (vehicle_id) REFERENCES vehicles (id)
    )
    ''')

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully.")
