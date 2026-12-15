import os
from datetime import datetime
import flet as ft
from database import BASE_DIR, format_db_error, get_db_connection
from utils.pdf_generator import generate_invoice_pdf
from utils.ui_helpers import open_file_os, show_snack


def _resolve_pdf_path(path: str | None) -> str | None:
    if not path:
        return None
    if os.path.exists(path):
        return path
    candidate = os.path.join(BASE_DIR, path)
    if os.path.exists(candidate):
        return candidate
    return None


def InvoicesView(page: ft.Page):
    search_field = ft.TextField(label="Buscar por cliente, vehículo, placa o técnico", suffix_icon="search", width=420)

    invoices_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Fecha")),
            ft.DataColumn(ft.Text("Cliente")),
            ft.DataColumn(ft.Text("Vehículo")),
            ft.DataColumn(ft.Text("Atendió")),
            ft.DataColumn(ft.Text("Monto Total")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
    )

    def _resolve_attended_by(cursor, repair_id: int, issuer_user_id: int | None) -> str | None:
        # 1. If the logged-in issuer is a technician or linked to a technician, use their name
        if issuer_user_id:
            cursor.execute(
                """
                SELECT u.role, u.full_name, t.first_name, t.last_name
                FROM users u
                LEFT JOIN technicians t ON t.user_id = u.id
                WHERE u.id = ?
                """,
                (issuer_user_id,),
            )
            issuer = cursor.fetchone()
            if issuer:
                if issuer["first_name"]:
                    return f"{issuer['first_name']} {issuer['last_name']}".strip()
                if issuer["role"] == "technician":
                    return issuer["full_name"]

        # 2. Otherwise fallback to the technician assigned to the repair
        cursor.execute(
            """
            SELECT t.first_name, t.last_name
            FROM repairs r
            JOIN technicians t ON r.technician_id = t.id
            WHERE r.id = ?
            """,
            (repair_id,),
        )
        tech = cursor.fetchone()
        if tech:
            return f"{tech['first_name']} {tech['last_name']}".strip()

        # 3. Last fallback: issuer full_name
        if issuer_user_id:
            u = cursor.execute("SELECT full_name FROM users WHERE id = ?", (issuer_user_id,)).fetchone()
            if u:
                return u["full_name"]
        return None

    def _fetch_repair_invoice_parts(cursor, repair_id: int):
        cursor.execute(
            """
            SELECT r.*, v.brand, v.model, v.year, v.plate, c.first_name, c.last_name,
                   t.first_name AS tech_first, t.last_name AS tech_last
            FROM repairs r
            JOIN vehicles v ON r.vehicle_id = v.id
            JOIN clients c ON v.client_id = c.id
            LEFT JOIN technicians t ON r.technician_id = t.id
            WHERE r.id = ?
            """,
            (repair_id,),
        )
        repair_data = cursor.fetchone()

        cursor.execute(
            """
            SELECT COALESCE(s.name, '(Servicio eliminado)') AS name, rs.price_at_moment
            FROM repair_services rs
            LEFT JOIN services s ON rs.service_id = s.id
            WHERE rs.repair_id = ?
            """,
            (repair_id,),
        )
        services = cursor.fetchall()

        cursor.execute(
            """
            SELECT COALESCE(p.name, '(Refacción eliminada)') AS name, rp.quantity, rp.price_at_moment
            FROM repair_parts rp
            LEFT JOIN parts p ON rp.part_id = p.id
            WHERE rp.repair_id = ?
            """,
            (repair_id,),
        )
        parts = cursor.fetchall()

        cursor.execute(
            "SELECT description, amount FROM repair_expenses WHERE repair_id = ?",
            (repair_id,),
        )
        expenses = cursor.fetchall()

        return repair_data, services, parts, expenses

    def load_invoices(search_query=None):
        conn = get_db_connection()
        cursor = conn.cursor()

        query = """
            SELECT i.*, c.first_name, c.last_name, v.brand, v.model, v.plate,
                   COALESCE(i.attended_by, TRIM(COALESCE(t.first_name, '') || ' ' || COALESCE(t.last_name, ''))) AS display_attended
            FROM invoices i
            JOIN repairs r ON i.repair_id = r.id
            JOIN vehicles v ON r.vehicle_id = v.id
            JOIN clients c ON v.client_id = c.id
            LEFT JOIN technicians t ON r.technician_id = t.id
        """

        if search_query and search_query.strip():
            q = f"%{search_query.strip()}%"
            query += """
                WHERE c.first_name LIKE ? OR c.last_name LIKE ?
                   OR v.plate LIKE ? OR v.brand LIKE ? OR v.model LIKE ?
                   OR i.attended_by LIKE ? OR t.first_name LIKE ? OR t.last_name LIKE ?
            """
            query += " ORDER BY i.id DESC"
            cursor.execute(query, (q, q, q, q, q, q, q, q))
        else:
            query += " ORDER BY i.id DESC"
            cursor.execute(query)

        rows = cursor.fetchall()
        conn.close()

        invoices_table.rows.clear()
        for row in rows:
            invoices_table.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row["id"]))),
                        ft.DataCell(ft.Text(row["issue_date"])),
                        ft.DataCell(ft.Text(f"{row['first_name']} {row['last_name']}")),
                        ft.DataCell(ft.Text(f"{row['brand']} {row['model']} ({row['plate']})")),
                        ft.DataCell(ft.Text(row["display_attended"] or "—")),
                        ft.DataCell(ft.Text(f"${row['total_amount']:,.2f}")),
                        ft.DataCell(
                            ft.Row([
                                ft.IconButton(
                                    "picture_as_pdf",
                                    icon_color="red",
                                    tooltip="Ver PDF",
                                    on_click=lambda e, r=row: open_or_regenerate_pdf(r),
                                ),
                            ])
                        ),
                    ]
                )
            )
        page.update()

    def open_or_regenerate_pdf(row):
        resolved = _resolve_pdf_path(row["pdf_path"])
        if resolved:
            ok, err = open_file_os(resolved)
            if not ok:
                show_snack(page, err or "No se pudo abrir el PDF.", is_error=True)
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            repair_data, services, parts, expenses = _fetch_repair_invoice_parts(cursor, row["repair_id"])
            if not repair_data:
                show_snack(page, "No se encontraron los datos de la reparación.", is_error=True)
                return
            attended_by = row["attended_by"] or _resolve_attended_by(cursor, row["repair_id"], row["issued_by_user_id"])
            pdf_path = generate_invoice_pdf(
                repair_data,
                services,
                parts,
                expenses,
                row["id"],
                row["issue_date"],
                attended_by=attended_by,
            )
            cursor.execute("UPDATE invoices SET pdf_path = ?, attended_by = ? WHERE id = ?", (pdf_path, attended_by, row["id"]))
            conn.commit()
            load_invoices(search_field.value)
            ok, err = open_file_os(pdf_path)
            if not ok:
                show_snack(page, err or "PDF regenerado, pero no pudo abrirse.", is_error=True)
            else:
                show_snack(page, "PDF regenerado y abierto.")
        except Exception as ex:
            show_snack(page, f"Error al regenerar PDF: {ex}", is_error=True)
        finally:
            conn.close()

    repair_dropdown = ft.Dropdown(label="Seleccionar Reparación Completada", width=440)

    def load_completed_repairs():
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT r.id, v.brand, v.model, v.plate, c.first_name, c.last_name, r.total_cost
            FROM repairs r
            JOIN vehicles v ON r.vehicle_id = v.id
            JOIN clients c ON v.client_id = c.id
            LEFT JOIN invoices i ON r.id = i.repair_id
            WHERE r.status = 'Completada' AND i.id IS NULL
            ORDER BY r.id DESC
            """
        )
        repairs = cursor.fetchall()
        conn.close()

        repair_dropdown.options = [
            ft.dropdown.Option(
                key=str(r["id"]),
                text=f"#{r['id']} - {r['brand']} {r['model']} ({r['plate']}) - {r['first_name']} {r['last_name']} - ${r['total_cost']:,.2f}",
            )
            for r in repairs
        ]

    def generate_invoice(e=None):
        if not repair_dropdown.value:
            show_snack(page, "Seleccione una reparación.", is_error=True)
            return

        repair_id = int(repair_dropdown.value)
        issuer_user_id = page.session.get("user_id")
        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("SELECT id FROM invoices WHERE repair_id = ?", (repair_id,))
            if cursor.fetchone():
                show_snack(page, "Esta reparación ya fue facturada.", is_error=True)
                return

            repair_data, services, parts, expenses = _fetch_repair_invoice_parts(cursor, repair_id)
            if not repair_data:
                show_snack(page, "La reparación seleccionada no existe.", is_error=True)
                return

            attended_by = _resolve_attended_by(cursor, repair_id, issuer_user_id)
            issue_date = datetime.now().strftime("%Y-%m-%d")
            total_amount = float(repair_data["total_cost"] or 0)

            cursor.execute(
                "INSERT INTO invoices (repair_id, issue_date, total_amount, issued_by_user_id, attended_by) VALUES (?, ?, ?, ?, ?)",
                (repair_id, issue_date, total_amount, issuer_user_id, attended_by),
            )
            invoice_id = cursor.lastrowid

            pdf_path = generate_invoice_pdf(
                repair_data,
                services,
                parts,
                expenses,
                invoice_id,
                issue_date,
                attended_by=attended_by,
            )

            cursor.execute("UPDATE invoices SET pdf_path = ? WHERE id = ?", (pdf_path, invoice_id))
            cursor.execute(
                "INSERT INTO transactions (type, amount, description, date, related_repair_id) VALUES (?, ?, ?, ?, ?)",
                ("Income", total_amount, f"Factura #{invoice_id} - Reparación #{repair_id}", issue_date, repair_id),
            )
            conn.commit()
        except Exception as ex:
            conn.rollback()
            show_snack(page, f"Error al generar factura: {format_db_error(ex)}", is_error=True)
            return
        finally:
            conn.close()

        page.close(dialog)
        load_invoices(search_field.value)
        show_snack(page, "Factura generada exitosamente")

        ok, err = open_file_os(pdf_path)
        if not ok and err:
            show_snack(page, err, is_error=True)

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Generar Nueva Factura"),
        content=ft.Column([
            ft.Text("Solo se muestran reparaciones completadas sin facturar."),
            repair_dropdown,
        ], tight=True, width=460),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(dialog)),
            ft.ElevatedButton("Generar Factura", on_click=generate_invoice),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def open_add_dialog(e):
        load_completed_repairs()
        if not repair_dropdown.options:
            show_snack(page, "No hay reparaciones completadas pendientes por facturar.")
            return
        repair_dropdown.value = None
        page.open(dialog)

    search_field.on_change = lambda e: load_invoices(search_field.value)
    search_field.on_submit = lambda e: load_invoices(search_field.value)

    load_invoices()

    return ft.Container(
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de Facturas", size=30, weight=ft.FontWeight.BOLD),
                        ft.ElevatedButton(
                            "Nueva Factura",
                            icon="add",
                            on_click=open_add_dialog,
                            bgcolor="primary",
                            color="black",
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Divider(),
                ft.Row([search_field], alignment=ft.MainAxisAlignment.END),
                ft.Container(
                    content=invoices_table,
                    border=ft.border.all(1, "outline"),
                    border_radius=10,
                    padding=10,
                    expand=True,
                ),
            ],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        ),
    )
