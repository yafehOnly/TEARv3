import hashlib
import os
import py_compile
import sqlite3
import sys
import tempfile
import unittest

TEAR_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TEAR_DIR not in sys.path:
    sys.path.insert(0, TEAR_DIR)

import database
from utils import camera_bridge, financial_report_generator, pdf_generator, ui_helpers


class DummySession:
    def __init__(self):
        self._data = {}

    def get(self, key):
        return self._data.get(key)

    def set(self, key, value):
        self._data[key] = value

    def remove(self, key):
        self._data.pop(key, None)

    def contains_key(self, key):
        return key in self._data


class DummyWindow:
    min_width = 0
    min_height = 0
    width = 0
    height = 0


class DummyPage:
    def __init__(self):
        self.route = "/"
        self.views = []
        self.session = DummySession()
        self.window = DummyWindow()
        self.title = ""
        self.padding = 0
        self.theme = None
        self.on_route_change = None
        self.on_view_pop = None
        self.opened = []
        self.closed = []

    def update(self):
        pass

    def open(self, control):
        self.opened.append(control)

    def close(self, control):
        self.closed.append(control)

    def go(self, route):
        self.route = route
        if self.on_route_change:
            self.on_route_change(route)


class TestTearAudit(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.orig_db = database.DB_NAME
        self.orig_inv = database.INVOICES_DIR
        self.orig_rep = database.REPORTS_DIR
        self.orig_photos = database.VEHICLE_PHOTOS_DIR

        database.DB_NAME = os.path.join(self.tmp_dir.name, "test_tear.db")
        database.INVOICES_DIR = os.path.join(self.tmp_dir.name, "invoices")
        database.REPORTS_DIR = os.path.join(self.tmp_dir.name, "reports")
        database.VEHICLE_PHOTOS_DIR = os.path.join(self.tmp_dir.name, "photos")

        pdf_generator.INVOICES_DIR = database.INVOICES_DIR
        financial_report_generator.REPORTS_DIR = database.REPORTS_DIR

        database.init_db()

    def tearDown(self):
        camera_bridge._camera_instance = None
        database.DB_NAME = self.orig_db
        database.INVOICES_DIR = self.orig_inv
        database.REPORTS_DIR = self.orig_rep
        database.VEHICLE_PHOTOS_DIR = self.orig_photos
        pdf_generator.INVOICES_DIR = self.orig_inv
        financial_report_generator.REPORTS_DIR = self.orig_rep
        self.tmp_dir.cleanup()

    def test_all_python_files_compile(self):
        for root, _, files in os.walk(TEAR_DIR):
            if "__pycache__" in root:
                continue
            for name in files:
                if name.endswith(".py"):
                    py_compile.compile(os.path.join(root, name), doraise=True)

    def test_password_hashing_and_legacy_upgrade(self):
        hashed = database.hash_password("secreto123")
        self.assertTrue(hashed.startswith("pbkdf2_sha256$"))
        ok, needs_rehash = database.verify_password("secreto123", hashed)
        self.assertTrue(ok)
        self.assertFalse(needs_rehash)

        bad, _ = database.verify_password("wrong", hashed)
        self.assertFalse(bad)

        legacy = hashlib.sha256("admin123".encode()).hexdigest()
        ok_legacy, rehash_legacy = database.verify_password("admin123", legacy)
        self.assertTrue(ok_legacy)
        self.assertTrue(rehash_legacy)

    def test_foreign_keys_enabled(self):
        conn = database.get_db_connection()
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        self.assertEqual(fk, 1)

        conn.execute(
            "INSERT INTO clients (first_name, last_name, phone, address) VALUES ('Ana', 'Pérez', '7571234567', 'Centro')"
        )
        client_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO vehicles (client_id, brand, model, year, plate, details) VALUES (?, 'Nissan', 'Tsuru', 2010, 'ABC123', '')",
            (client_id,),
        )
        conn.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))
        conn.close()

    def test_validation_helpers(self):
        self.assertEqual(ui_helpers.parse_number("150.5", "Precio"), 150.5)
        self.assertEqual(ui_helpers.parse_number("5", "Cantidad", as_int=True), 5)
        self.assertEqual(ui_helpers.validate_date_str("2026-12-14"), "2026-12-14")

        with self.assertRaises(ValueError):
            ui_helpers.parse_number("0", "Monto", allow_zero=False)
        with self.assertRaises(ValueError):
            ui_helpers.parse_number("...", "Precio")
        with self.assertRaises(ValueError):
            ui_helpers.validate_date_str("14/12/2026")

    def test_pdf_unicode_safety(self):
        repair_data = {
            "first_name": "José",
            "last_name": "Peña — “Cliente”",
            "brand": "VW",
            "model": "Jetta €",
            "year": 2020,
            "plate": "PUE-123",
        }
        services = [{"name": "Diagnóstico eléctrico 🔧", "price_at_moment": 500.0}]
        parts = [{"name": "Sensor MAF “OEM”", "quantity": 2, "price_at_moment": 850.0}]
        expenses = [{"description": "Grúa nocturna €", "amount": 300.0}]

        inv_path = pdf_generator.generate_invoice_pdf(repair_data, services, parts, expenses, 99, "2026-12-14")
        self.assertTrue(os.path.exists(inv_path))

        rep_path = financial_report_generator.generate_financial_report(
            "2026-12-01",
            "2026-12-31",
            [],
            [{"date": "2026-12-14", "description": "Venta extra 🚀", "amount": 250.0}],
            [{"date": "2026-12-14", "period_type": "Único", "description": "Café ☕", "amount": 100.0}],
            "Mensual - 12/2026",
        )
        self.assertTrue(os.path.exists(rep_path))

    def test_camera_singleton_and_qr_cleanup(self):
        mgr1 = camera_bridge.get_camera_manager(database.VEHICLE_PHOTOS_DIR)
        mgr2 = camera_bridge.get_camera_manager(database.VEHICLE_PHOTOS_DIR)
        self.assertIs(mgr1, mgr2)

        qr1, url1 = mgr1.iniciar_servicio("TEST_1.jpg", lambda p: None)
        qr2, url2 = mgr1.iniciar_servicio("TEST_2.jpg", lambda p: None)
        self.assertTrue(url1.startswith("http://"))
        self.assertEqual(url1, url2)
        self.assertFalse(os.path.exists(qr1))
        self.assertTrue(os.path.exists(qr2))

    def test_main_navigation_login_enter_and_rbac(self):
        import main as app_main

        page = DummyPage()
        app_main.main(page)
        self.assertEqual(page.route, "/")
        self.assertEqual(len(page.views), 1)

        # Locate login fields and submit with Enter (on_submit)
        login_col = page.views[0].controls[0].content.content
        username_field = login_col.controls[4]
        password_field = login_col.controls[5]
        self.assertTrue(username_field.autofocus)
        self.assertIsNotNone(username_field.on_submit)
        self.assertIsNotNone(password_field.on_submit)

        # Wrong credentials -> stays on "/" and opens snackbar
        username_field.value = "admin"
        password_field.value = "wrong"
        password_field.on_submit(None)
        self.assertEqual(page.route, "/")
        self.assertTrue(len(page.opened) >= 1)

        # Correct credentials via Enter on password_field
        username_field.value = "admin"
        password_field.value = "admin123"
        password_field.on_submit(None)
        self.assertEqual(page.route, "/dashboard")
        self.assertEqual(page.session.get("role"), "admin")

        # Navigate all admin routes
        for route in [
            "/clients",
            "/vehicles",
            "/services",
            "/parts",
            "/technicians",
            "/tools",
            "/repairs",
            "/invoices",
            "/finances",
            "/users",
            "/dashboard",
        ]:
            page.go(route)
            self.assertEqual(page.route, route)

        # Switch to technician role and verify RBAC blocks restricted routes
        page.session.set("role", "technician")
        for restricted in ["/services", "/finances", "/users", "/technicians"]:
            page.go(restricted)
            self.assertEqual(page.route, "/dashboard")

        # Logout clears session
        page.go("/")
        self.assertIsNone(page.session.get("user_id"))

    def test_repairs_stock_and_invoice_flow(self):
        from views.repairs_view import RepairsView
        from views.invoices_view import InvoicesView

        conn = database.get_db_connection()
        cur = conn.cursor()
        cur.execute("INSERT INTO clients (first_name, last_name, phone) VALUES ('Juan', 'Lopez', '7571112233')")
        cid = cur.lastrowid
        cur.execute("INSERT INTO vehicles (client_id, brand, model, year, plate) VALUES (?, 'Toyota', 'Corolla', 2021, 'XYZ999')", (cid,))
        vid = cur.lastrowid
        cur.execute("INSERT INTO technicians (first_name, last_name, phone) VALUES ('Carlos', 'Ruiz', '7579998877')")
        tid = cur.lastrowid
        cur.execute("INSERT INTO services (name, description, price) VALUES ('Afinación 10,000 km', 'Completa', 1200.0)")
        sid = cur.lastrowid
        cur.execute("INSERT INTO parts (name, stock, base_price) VALUES ('Bujía Iridium', 10, 150.0)")
        pid = cur.lastrowid
        conn.commit()
        conn.close()

        page = DummyPage()
        page.session.set("user_id", 1)
        page.session.set("role", "admin")

        RepairsView(page)
        # Verify open_add_dialog works and dialog opened
        repairs_container = RepairsView(page)
        header_row = repairs_container.content.controls[0]
        new_repair_btn = header_row.controls[1]
        new_repair_btn.on_click(None)
        repair_dlg = page.opened[-1]
        col = repair_dlg.content.content

        # col controls:
        # 0: invoiced_banner, 1: vehicle_dropdown, 2: technician_dropdown, 3: status_dropdown,
        # 4: general_details, 5: Divider, 6: Text Servicios, 7: Row(service_dropdown, add_btn), ...
        # 10: Text Refacciones, 11: Row(part_dropdown, part_qty, part_price, add_part_btn)
        vehicle_dd = col.controls[1]
        tech_dd = col.controls[2]
        status_dd = col.controls[3]
        service_row = col.controls[7]
        part_row = col.controls[11]

        vehicle_dd.value = str(vid)
        tech_dd.value = str(tid)
        status_dd.value = "Completada"
        service_row.controls[0].value = str(sid)
        service_row.controls[1].on_click(None)

        part_row.controls[0].value = str(pid)
        part_row.controls[1].value = "3"
        part_row.controls[2].value = "150"
        part_row.controls[3].on_click(None)

        # Save repair
        save_btn = repair_dlg.actions[1]
        save_btn.on_click(None)

        conn = database.get_db_connection()
        stock_after = conn.execute("SELECT stock FROM parts WHERE id = ?", (pid,)).fetchone()[0]
        repair_row = conn.execute("SELECT * FROM repairs ORDER BY id DESC LIMIT 1").fetchone()
        conn.close()

        self.assertEqual(stock_after, 7)
        self.assertEqual(repair_row["total_cost"], 1650.0)
        self.assertIsNotNone(repair_row["end_date"])

        # Now generate invoice for completed repair
        inv_container = InvoicesView(page)
        inv_btn = inv_container.content.controls[0].controls[1]
        inv_btn.on_click(None)
        inv_dlg = page.opened[-1]
        inv_dd = inv_dlg.content.controls[1]
        inv_dd.value = str(repair_row["id"])
        inv_dlg.actions[1].on_click(None)

        conn = database.get_db_connection()
        invoice = conn.execute("SELECT * FROM invoices WHERE repair_id = ?", (repair_row["id"],)).fetchone()
        tx = conn.execute("SELECT * FROM transactions WHERE related_repair_id = ?", (repair_row["id"],)).fetchone()
        conn.close()

        self.assertIsNotNone(invoice)
        self.assertTrue(os.path.exists(invoice["pdf_path"]))
        self.assertIsNotNone(tx)
        self.assertEqual(tx["amount"], 1650.0)

    def test_technician_linked_to_user_and_invoice_attended_by(self):
        from PyPDF2 import PdfReader
        from views.invoices_view import InvoicesView

        conn = database.get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, 'technician', ?)",
            ("daniel", database.hash_password("tecnico123"), "Daniel Simon"),
        )
        tech_uid = cur.lastrowid
        cur.execute(
            "INSERT INTO technicians (first_name, last_name, phone, user_id) VALUES ('Daniel', 'Simon', '7571266714', ?)",
            (tech_uid,),
        )
        tech_id = cur.lastrowid

        # Duplicate user_id link must be rejected by UNIQUE constraint
        with self.assertRaises(sqlite3.IntegrityError):
            cur.execute(
                "INSERT INTO technicians (first_name, last_name, phone, user_id) VALUES ('Otro', 'Tecnico', '7570000000', ?)",
                (tech_uid,),
            )

        cur.execute("INSERT INTO clients (first_name, last_name, phone) VALUES ('Laura', 'Sánchez', '7571033344')")
        cid = cur.lastrowid
        cur.execute("INSERT INTO vehicles (client_id, brand, model, year, plate) VALUES (?, 'Honda', 'Civic', 2017, 'GRO-309-C')", (cid,))
        vid = cur.lastrowid
        cur.execute(
            "INSERT INTO repairs (vehicle_id, technician_id, status, general_details, start_date, end_date, total_cost) VALUES (?, ?, 'Completada', 'Falla eléctrica', '2026-12-14', '2026-12-14', 500.0)",
            (vid, tech_id),
        )
        rid = cur.lastrowid
        conn.commit()
        conn.close()

        # Simulate logged-in technician user generating an invoice
        page = DummyPage()
        page.session.set("user_id", tech_uid)
        page.session.set("role", "technician")
        page.session.set("full_name", "Daniel Simon")

        inv_container = InvoicesView(page)
        inv_btn = inv_container.content.controls[0].controls[1]
        inv_btn.on_click(None)
        inv_dlg = page.opened[-1]
        inv_dd = inv_dlg.content.controls[1]
        inv_dd.value = str(rid)
        inv_dlg.actions[1].on_click(None)

        conn = database.get_db_connection()
        invoice = conn.execute("SELECT * FROM invoices WHERE repair_id = ?", (rid,)).fetchone()
        conn.close()

        self.assertEqual(invoice["issued_by_user_id"], tech_uid)
        self.assertEqual(invoice["attended_by"], "Daniel Simon")

        reader = PdfReader(invoice["pdf_path"])
        pdf_text = "\n".join(p.extract_text() or "" for p in reader.pages)
        self.assertIn("Te atendió: Daniel Simon", pdf_text)

    def test_camera_bridge_security_headers_csrf_and_upload_validation(self):
        import io
        import re
        from PIL import Image

        received_paths = []
        mgr = camera_bridge.get_camera_manager(database.VEHICLE_PHOTOS_DIR)
        mgr.nombre_archivo_actual = "SEC_TEST.jpg"
        mgr.callback_exito = lambda p: received_paths.append(p)
        client = mgr.app.test_client()

        # Verify custom WSGI handler strips Werkzeug/Python version
        self.assertEqual(camera_bridge._SecureRequestHandler.version_string(None), "TEAR-Cam")

        # 1. GET / must include security headers and hidden CSRF token
        resp = client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertIn("frame-ancestors 'none'", resp.headers.get("Content-Security-Policy", ""))

        html = resp.get_data(as_text=True)
        m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        self.assertIsNotNone(m)
        csrf_token = m.group(1)

        # 2. 404 routes like /favicon.ico must also include security headers
        fav = client.get("/favicon.ico")
        self.assertEqual(fav.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(fav.headers.get("X-Frame-Options"), "DENY")

        # 3. POST without CSRF token must be rejected (403)
        img_buf = io.BytesIO()
        Image.new("RGB", (10, 10), color="red").save(img_buf, format="PNG")
        img_bytes = img_buf.getvalue()

        r_no_csrf = client.post(
            "/",
            data={"file": (io.BytesIO(img_bytes), "test.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(r_no_csrf.status_code, 403)

        # 4. POST with valid CSRF but invalid file type must be rejected (400)
        r_bad_ext = client.post(
            "/",
            data={"csrf_token": csrf_token, "file": (io.BytesIO(b"MZ1234"), "malware.exe")},
            content_type="multipart/form-data",
        )
        self.assertEqual(r_bad_ext.status_code, 400)

        # 5. Fresh CSRF token + valid PNG image succeeds (200)
        resp2 = client.get("/")
        csrf_token2 = re.search(r'name="csrf_token"\s+value="([^"]+)"', resp2.get_data(as_text=True)).group(1)
        r_ok = client.post(
            "/",
            data={"csrf_token": csrf_token2, "file": (io.BytesIO(img_bytes), "evidencia.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(len(received_paths), 1)
        self.assertTrue(os.path.exists(received_paths[0]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
