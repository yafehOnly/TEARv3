from datetime import datetime
import flet as ft
from database import format_db_error, get_db_connection
from utils.ui_helpers import confirm_delete_dialog, parse_number, safe_focus, show_snack


def RepairsView(page: ft.Page):
    search_field = ft.TextField(label="Buscar por placa o cliente", suffix_icon="search", width=400)

    repairs_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Vehículo")),
            ft.DataColumn(ft.Text("Cliente")),
            ft.DataColumn(ft.Text("Detalles Generales")),
            ft.DataColumn(ft.Text("Estado")),
            ft.DataColumn(ft.Text("Costo Total")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
    )

    def load_repairs(search_query=None):
        conn = get_db_connection()
        cursor = conn.cursor()

        query = """
            SELECT r.*, v.plate, v.brand, v.model, c.first_name, c.last_name,
                   EXISTS(SELECT 1 FROM invoices i WHERE i.repair_id = r.id) AS is_invoiced
            FROM repairs r
            JOIN vehicles v ON r.vehicle_id = v.id
            JOIN clients c ON v.client_id = c.id
        """

        if search_query and search_query.strip():
            q = f"%{search_query.strip()}%"
            query += " WHERE v.plate LIKE ? OR c.first_name LIKE ? OR c.last_name LIKE ?"
            query += " ORDER BY r.id DESC"
            cursor.execute(query, (q, q, q))
        else:
            query += " ORDER BY r.id DESC"
            cursor.execute(query)

        rows = cursor.fetchall()
        conn.close()

        repairs_table.rows.clear()
        for row in rows:
            status_color = "orange" if row["status"] == "En Proceso" else ("green" if row["status"] == "Completada" else "red")
            status_label = f"{row['status']} (Facturada)" if row["is_invoiced"] else row["status"]
            repairs_table.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row["id"]))),
                        ft.DataCell(ft.Text(f"{row['brand']} {row['model']} ({row['plate']})")),
                        ft.DataCell(ft.Text(f"{row['first_name']} {row['last_name']}")),
                        ft.DataCell(ft.Text(row["general_details"] or "")),
                        ft.DataCell(
                            ft.Container(
                                content=ft.Text(status_label, color="white", size=12),
                                bgcolor=status_color,
                                padding=ft.padding.symmetric(horizontal=8, vertical=4),
                                border_radius=5,
                            )
                        ),
                        ft.DataCell(ft.Text(f"${(row['total_cost'] or 0):.2f}")),
                        ft.DataCell(
                            ft.Row([
                                ft.IconButton(
                                    "edit",
                                    icon_color="blue",
                                    tooltip="Editar/Detalles",
                                    on_click=lambda e, r=row: open_edit_dialog(r),
                                ),
                                ft.IconButton(
                                    "delete",
                                    icon_color="red",
                                    tooltip="Eliminar",
                                    on_click=lambda e, r=row: request_delete_repair(r),
                                ),
                            ])
                        ),
                    ]
                )
            )
        page.update()

    def request_delete_repair(row):
        if row["is_invoiced"]:
            show_snack(page, "No se puede eliminar una reparación que ya tiene factura.", is_error=True)
            return

        def do_delete():
            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                if row["status"] != "Cancelada":
                    cursor.execute("SELECT part_id, quantity FROM repair_parts WHERE repair_id = ?", (row["id"],))
                    for rp in cursor.fetchall():
                        cursor.execute("UPDATE parts SET stock = stock + ? WHERE id = ?", (rp["quantity"], rp["part_id"]))

                cursor.execute("DELETE FROM repair_services WHERE repair_id = ?", (row["id"],))
                cursor.execute("DELETE FROM repair_parts WHERE repair_id = ?", (row["id"],))
                cursor.execute("DELETE FROM repair_expenses WHERE repair_id = ?", (row["id"],))
                cursor.execute("DELETE FROM repairs WHERE id = ?", (row["id"],))
                conn.commit()
                load_repairs(search_field.value)
                show_snack(page, "Reparación eliminada")
            except Exception as ex:
                conn.rollback()
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        confirm_delete_dialog(
            page,
            "Eliminar Reparación",
            f"¿Seguro que deseas eliminar la reparación #{row['id']}?",
            do_delete,
        )

    # --- Dialog Components ---
    vehicle_dropdown = ft.Dropdown(label="Vehículo")
    technician_dropdown = ft.Dropdown(label="Técnico Responsable")
    status_dropdown = ft.Dropdown(
        label="Estado",
        options=[
            ft.dropdown.Option("En Proceso"),
            ft.dropdown.Option("Completada"),
            ft.dropdown.Option("Cancelada"),
        ],
        value="En Proceso",
    )
    general_details = ft.TextField(label="Detalles Generales", multiline=True)
    invoiced_banner = ft.Container(
        visible=False,
        bgcolor="amber900",
        padding=10,
        border_radius=8,
        content=ft.Text(
            "Esta reparación ya fue facturada. Los conceptos, costos y estado están bloqueados para conservar la integridad contable.",
            color="white",
            size=12,
        ),
    )

    selected_services = []
    selected_parts = []
    selected_expenses = []
    current_repair_id = None
    current_is_invoiced = False

    services_list_view = ft.ListView(height=130, spacing=6)
    parts_list_view = ft.ListView(height=130, spacing=6)
    expenses_list_view = ft.ListView(height=130, spacing=6)

    service_dropdown = ft.Dropdown(label="Agregar Servicio", expand=True)
    part_dropdown = ft.Dropdown(label="Agregar Refacción", expand=True)
    part_qty = ft.TextField(
        label="Cant.",
        width=70,
        value="1",
        input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9]"),
    )
    part_price = ft.TextField(
        label="Precio Unit.",
        width=110,
        value="0.00",
        input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9.]"),
    )

    expense_desc = ft.TextField(label="Descripción Gasto", expand=True)
    expense_amount = ft.TextField(
        label="Monto",
        width=110,
        value="0.00",
        input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9.]"),
    )

    total_label = ft.Text("Total Estimado: $0.00", size=18, weight=ft.FontWeight.BOLD, color="amber")

    def calculate_total() -> float:
        total = sum(s["price"] for s in selected_services)
        total += sum(p["price"] * p["quantity"] for p in selected_parts)
        total += sum(ex["amount"] for ex in selected_expenses)
        return total

    def refresh_total_label():
        total_label.value = f"Total Estimado: ${calculate_total():,.2f}"

    def update_part_price_field(e):
        if not part_dropdown.value:
            return
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT base_price FROM parts WHERE id = ?", (int(part_dropdown.value),))
        res = cursor.fetchone()
        conn.close()
        if res:
            part_price.value = str(res["base_price"])
            page.update()

    part_dropdown.on_change = update_part_price_field

    def load_dropdowns():
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT v.id, v.brand, v.model, v.plate, c.first_name, c.last_name FROM vehicles v JOIN clients c ON v.client_id = c.id ORDER BY v.id DESC"
        )
        vehicle_dropdown.options = [
            ft.dropdown.Option(key=str(v["id"]), text=f"{v['brand']} {v['model']} - {v['plate']} ({v['first_name']} {v['last_name']})")
            for v in cursor.fetchall()
        ]

        cursor.execute("SELECT id, first_name, last_name FROM technicians ORDER BY first_name")
        technician_dropdown.options = [
            ft.dropdown.Option(key=str(t["id"]), text=f"{t['first_name']} {t['last_name']}")
            for t in cursor.fetchall()
        ]

        cursor.execute("SELECT id, name, price FROM services ORDER BY name")
        service_dropdown.options = [
            ft.dropdown.Option(key=str(s["id"]), text=f"{s['name']} (${s['price']:.2f})")
            for s in cursor.fetchall()
        ]

        cursor.execute("SELECT id, name, base_price, stock FROM parts ORDER BY name")
        part_dropdown.options = [
            ft.dropdown.Option(key=str(p["id"]), text=f"{p['name']} (${p['base_price']:.2f}) - Stock: {p['stock']}")
            for p in cursor.fetchall()
        ]

        conn.close()

    def update_services_list():
        services_list_view.controls.clear()
        for idx, s in enumerate(selected_services):
            services_list_view.controls.append(
                ft.ListTile(
                    title=ft.Text(s["name"]),
                    subtitle=ft.Text(f"${s['price']:.2f}"),
                    trailing=None if current_is_invoiced else ft.IconButton("delete", on_click=lambda e, i=idx: remove_service(i)),
                )
            )
        refresh_total_label()
        page.update()

    def update_parts_list():
        parts_list_view.controls.clear()
        for idx, p in enumerate(selected_parts):
            parts_list_view.controls.append(
                ft.ListTile(
                    title=ft.Text(f"{p['name']} (x{p['quantity']})"),
                    subtitle=ft.Text(f"${p['price'] * p['quantity']:.2f} (${p['price']:.2f} c/u)"),
                    trailing=None if current_is_invoiced else ft.IconButton("delete", on_click=lambda e, i=idx: remove_part(i)),
                )
            )
        refresh_total_label()
        page.update()

    def update_expenses_list():
        expenses_list_view.controls.clear()
        for idx, ex in enumerate(selected_expenses):
            expenses_list_view.controls.append(
                ft.ListTile(
                    title=ft.Text(ex["description"]),
                    subtitle=ft.Text(f"${ex['amount']:.2f}"),
                    trailing=None if current_is_invoiced else ft.IconButton("delete", on_click=lambda e, i=idx: remove_expense(i)),
                )
            )
        refresh_total_label()
        page.update()

    def remove_service(index):
        if 0 <= index < len(selected_services):
            selected_services.pop(index)
            update_services_list()

    def remove_part(index):
        if 0 <= index < len(selected_parts):
            selected_parts.pop(index)
            update_parts_list()

    def remove_expense(index):
        if 0 <= index < len(selected_expenses):
            selected_expenses.pop(index)
            update_expenses_list()

    def add_service_to_list(e=None):
        if current_is_invoiced:
            return
        if not service_dropdown.value:
            show_snack(page, "Selecciona un servicio para agregar.", is_error=True)
            return
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM services WHERE id = ?", (int(service_dropdown.value),))
        service = cursor.fetchone()
        conn.close()
        if not service:
            show_snack(page, "El servicio seleccionado ya no existe.", is_error=True)
            return

        selected_services.append({
            "id": service["id"],
            "name": service["name"],
            "price": float(service["price"]),
        })
        update_services_list()

    def add_part_to_list(e=None):
        if current_is_invoiced:
            return
        if not part_dropdown.value:
            show_snack(page, "Selecciona una refacción para agregar.", is_error=True)
            return

        try:
            qty = parse_number(part_qty.value, "Cantidad", as_int=True, min_value=0, allow_zero=False)
            price = parse_number(part_price.value, "Precio Unitario", as_int=False, min_value=0.0, allow_zero=True)
        except ValueError as err:
            show_snack(page, str(err), is_error=True)
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM parts WHERE id = ?", (int(part_dropdown.value),))
        part = cursor.fetchone()
        conn.close()
        if not part:
            show_snack(page, "La refacción seleccionada ya no existe.", is_error=True)
            return

        selected_parts.append({
            "id": part["id"],
            "name": part["name"],
            "price": price,
            "quantity": qty,
        })
        part_qty.value = "1"
        update_parts_list()

    def add_expense_to_list(e=None):
        if current_is_invoiced:
            return
        desc = (expense_desc.value or "").strip()
        if not desc:
            show_snack(page, "Ingresa la descripción del gasto extra.", is_error=True)
            return
        try:
            amount = parse_number(expense_amount.value, "Monto del gasto", as_int=False, min_value=0.0, allow_zero=False)
        except ValueError as err:
            show_snack(page, str(err), is_error=True)
            return

        selected_expenses.append({"description": desc, "amount": amount})
        expense_desc.value = ""
        expense_amount.value = "0.00"
        update_expenses_list()

    part_qty.on_submit = add_part_to_list
    part_price.on_submit = add_part_to_list
    expense_desc.on_submit = lambda e: safe_focus(expense_amount)
    expense_amount.on_submit = add_expense_to_list

    add_service_btn = ft.IconButton("add", tooltip="Agregar servicio", on_click=add_service_to_list)
    add_part_btn = ft.IconButton("add", tooltip="Agregar refacción", on_click=add_part_to_list)
    add_expense_btn = ft.IconButton("add", tooltip="Agregar gasto", on_click=add_expense_to_list)

    def _set_controls_editable(editable: bool):
        status_dropdown.disabled = not editable
        service_dropdown.disabled = not editable
        add_service_btn.disabled = not editable
        part_dropdown.disabled = not editable
        part_qty.disabled = not editable
        part_price.disabled = not editable
        add_part_btn.disabled = not editable
        expense_desc.disabled = not editable
        expense_amount.disabled = not editable
        add_expense_btn.disabled = not editable
        invoiced_banner.visible = not editable

    def save_repair(e=None):
        if not vehicle_dropdown.value or not technician_dropdown.value:
            show_snack(page, "Vehículo y Técnico son obligatorios.", is_error=True)
            return

        total_cost = calculate_total()
        current_date = datetime.now().strftime("%Y-%m-%d")
        new_status = status_dropdown.value or "En Proceso"
        details_val = (general_details.value or "").strip()

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            if current_repair_id:
                cursor.execute("SELECT status, end_date FROM repairs WHERE id = ?", (current_repair_id,))
                existing_repair = cursor.fetchone()
                if not existing_repair:
                    show_snack(page, "La reparación ya no existe.", is_error=True)
                    return

                if current_is_invoiced:
                    cursor.execute(
                        "UPDATE repairs SET vehicle_id=?, technician_id=?, general_details=? WHERE id=?",
                        (int(vehicle_dropdown.value), int(technician_dropdown.value), details_val, current_repair_id),
                    )
                    conn.commit()
                    page.close(dialog)
                    load_repairs(search_field.value)
                    show_snack(page, "Detalles de reparación actualizados")
                    return

                old_status = existing_repair["status"]
                end_date = existing_repair["end_date"]
                if new_status == "Completada":
                    end_date = end_date or current_date
                else:
                    end_date = None

                # Restore previous parts stock if old status was not Cancelada
                if old_status != "Cancelada":
                    cursor.execute("SELECT part_id, quantity FROM repair_parts WHERE repair_id = ?", (current_repair_id,))
                    for old_p in cursor.fetchall():
                        cursor.execute("UPDATE parts SET stock = stock + ? WHERE id = ?", (old_p["quantity"], old_p["part_id"]))

                # Validate and deduct new parts stock if new status is not Cancelada
                if new_status != "Cancelada":
                    needed_by_part: dict[int, int] = {}
                    for p in selected_parts:
                        needed_by_part[p["id"]] = needed_by_part.get(p["id"], 0) + p["quantity"]

                    for part_id, needed_qty in needed_by_part.items():
                        cursor.execute("SELECT name, stock FROM parts WHERE id = ?", (part_id,))
                        db_part = cursor.fetchone()
                        if not db_part:
                            raise ValueError(f"La refacción ID {part_id} ya no existe.")
                        if db_part["stock"] < needed_qty:
                            raise ValueError(f"Stock insuficiente para '{db_part['name']}'. Disponible: {db_part['stock']}, requerido: {needed_qty}.")
                        cursor.execute("UPDATE parts SET stock = stock - ? WHERE id = ?", (needed_qty, part_id))

                cursor.execute(
                    "UPDATE repairs SET vehicle_id=?, technician_id=?, status=?, general_details=?, end_date=?, total_cost=? WHERE id=?",
                    (int(vehicle_dropdown.value), int(technician_dropdown.value), new_status, details_val, end_date, total_cost, current_repair_id),
                )
                cursor.execute("DELETE FROM repair_services WHERE repair_id=?", (current_repair_id,))
                cursor.execute("DELETE FROM repair_parts WHERE repair_id=?", (current_repair_id,))
                cursor.execute("DELETE FROM repair_expenses WHERE repair_id=?", (current_repair_id,))
                target_id = current_repair_id
            else:
                # New repair: validate and deduct stock unless status is Cancelada
                if new_status != "Cancelada":
                    needed_by_part = {}
                    for p in selected_parts:
                        needed_by_part[p["id"]] = needed_by_part.get(p["id"], 0) + p["quantity"]

                    for part_id, needed_qty in needed_by_part.items():
                        cursor.execute("SELECT name, stock FROM parts WHERE id = ?", (part_id,))
                        db_part = cursor.fetchone()
                        if not db_part:
                            raise ValueError(f"La refacción ID {part_id} ya no existe.")
                        if db_part["stock"] < needed_qty:
                            raise ValueError(f"Stock insuficiente para '{db_part['name']}'. Disponible: {db_part['stock']}, requerido: {needed_qty}.")
                        cursor.execute("UPDATE parts SET stock = stock - ? WHERE id = ?", (needed_qty, part_id))

                end_date = current_date if new_status == "Completada" else None
                cursor.execute(
                    "INSERT INTO repairs (vehicle_id, technician_id, status, general_details, start_date, end_date, total_cost) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (int(vehicle_dropdown.value), int(technician_dropdown.value), new_status, details_val, current_date, end_date, total_cost),
                )
                target_id = cursor.lastrowid

            for s in selected_services:
                cursor.execute(
                    "INSERT INTO repair_services (repair_id, service_id, price_at_moment) VALUES (?, ?, ?)",
                    (target_id, s["id"], s["price"]),
                )

            for p in selected_parts:
                cursor.execute(
                    "INSERT INTO repair_parts (repair_id, part_id, quantity, price_at_moment) VALUES (?, ?, ?, ?)",
                    (target_id, p["id"], p["quantity"], p["price"]),
                )

            for ex in selected_expenses:
                cursor.execute(
                    "INSERT INTO repair_expenses (repair_id, description, amount) VALUES (?, ?, ?)",
                    (target_id, ex["description"], ex["amount"]),
                )

            conn.commit()
            page.close(dialog)
            load_repairs(search_field.value)
            show_snack(page, "Reparación guardada exitosamente")
        except ValueError as err:
            conn.rollback()
            show_snack(page, str(err), is_error=True)
        except Exception as ex:
            conn.rollback()
            show_snack(page, format_db_error(ex), is_error=True)
        finally:
            conn.close()

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Detalles de Reparación"),
        content=ft.Container(
            width=640,
            content=ft.Column([
                invoiced_banner,
                vehicle_dropdown,
                technician_dropdown,
                status_dropdown,
                general_details,
                ft.Divider(),
                ft.Text("Servicios", weight=ft.FontWeight.BOLD),
                ft.Row([service_dropdown, add_service_btn]),
                services_list_view,
                ft.Divider(),
                ft.Text("Refacciones", weight=ft.FontWeight.BOLD),
                ft.Row([part_dropdown, part_qty, part_price, add_part_btn]),
                parts_list_view,
                ft.Divider(),
                ft.Text("Gastos Extra", weight=ft.FontWeight.BOLD),
                ft.Row([expense_desc, expense_amount, add_expense_btn]),
                expenses_list_view,
                ft.Divider(),
                ft.Row([total_label], alignment=ft.MainAxisAlignment.END),
            ], scroll=ft.ScrollMode.AUTO, height=540),
        ),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(dialog)),
            ft.ElevatedButton("Guardar Reparación", on_click=save_repair),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def open_add_dialog(e):
        nonlocal current_repair_id, current_is_invoiced
        load_dropdowns()
        if not vehicle_dropdown.options:
            show_snack(page, "Primero registra al menos un vehículo.", is_error=True)
            return
        if not technician_dropdown.options:
            show_snack(page, "Primero registra al menos un técnico.", is_error=True)
            return

        current_repair_id = None
        current_is_invoiced = False
        _set_controls_editable(True)

        vehicle_dropdown.value = None
        # Pre-select the technician linked to the current logged-in user, if any
        current_user_id = page.session.get("user_id")
        default_tech_id = None
        if current_user_id:
            conn = get_db_connection()
            tech_row = conn.execute("SELECT id FROM technicians WHERE user_id = ?", (current_user_id,)).fetchone()
            conn.close()
            if tech_row:
                default_tech_id = str(tech_row["id"])
        technician_dropdown.value = default_tech_id
        status_dropdown.value = "En Proceso"
        general_details.value = ""
        part_qty.value = "1"
        part_price.value = "0.00"
        expense_desc.value = ""
        expense_amount.value = "0.00"

        selected_services.clear()
        selected_parts.clear()
        selected_expenses.clear()
        update_services_list()
        update_parts_list()
        update_expenses_list()

        dialog.title = ft.Text("Nueva Reparación")
        page.open(dialog)

    def open_edit_dialog(row):
        nonlocal current_repair_id, current_is_invoiced
        current_repair_id = row["id"]
        current_is_invoiced = bool(row["is_invoiced"])
        load_dropdowns()
        _set_controls_editable(not current_is_invoiced)

        vehicle_dropdown.value = str(row["vehicle_id"])
        technician_dropdown.value = str(row["technician_id"])
        status_dropdown.value = row["status"]
        general_details.value = row["general_details"] or ""

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT rs.*, COALESCE(s.name, '(Servicio eliminado)') AS name FROM repair_services rs LEFT JOIN services s ON rs.service_id = s.id WHERE rs.repair_id = ?",
            (row["id"],),
        )
        selected_services.clear()
        for s in cursor.fetchall():
            selected_services.append({"id": s["service_id"], "name": s["name"], "price": float(s["price_at_moment"])})

        cursor.execute(
            "SELECT rp.*, COALESCE(p.name, '(Refacción eliminada)') AS name FROM repair_parts rp LEFT JOIN parts p ON rp.part_id = p.id WHERE rp.repair_id = ?",
            (row["id"],),
        )
        selected_parts.clear()
        for p in cursor.fetchall():
            selected_parts.append({
                "id": p["part_id"],
                "name": p["name"],
                "price": float(p["price_at_moment"]),
                "quantity": int(p["quantity"]),
            })

        cursor.execute("SELECT * FROM repair_expenses WHERE repair_id = ?", (row["id"],))
        selected_expenses.clear()
        for ex in cursor.fetchall():
            selected_expenses.append({"description": ex["description"], "amount": float(ex["amount"])})

        conn.close()

        update_services_list()
        update_parts_list()
        update_expenses_list()

        dialog.title = ft.Text(f"Editar Reparación #{row['id']}")
        page.open(dialog)

    search_field.on_change = lambda e: load_repairs(search_field.value)
    search_field.on_submit = lambda e: load_repairs(search_field.value)

    load_repairs()

    return ft.Container(
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de Reparaciones", size=30, weight=ft.FontWeight.BOLD),
                        ft.ElevatedButton(
                            "Nueva Reparación",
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
                    content=repairs_table,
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
