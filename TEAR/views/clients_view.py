import flet as ft
from database import format_db_error, get_db_connection
from utils.ui_helpers import confirm_delete_dialog, safe_focus, show_snack


def ClientsView(page: ft.Page):
    search_field = ft.TextField(label="Buscar por nombre o teléfono", suffix_icon="search", width=320)

    clients_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Nombre")),
            ft.DataColumn(ft.Text("Apellido")),
            ft.DataColumn(ft.Text("Teléfono")),
            ft.DataColumn(ft.Text("Dirección")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
    )

    def load_clients(search_query=None):
        conn = get_db_connection()
        cursor = conn.cursor()
        if search_query and search_query.strip():
            q = f"%{search_query.strip()}%"
            cursor.execute(
                "SELECT * FROM clients WHERE phone LIKE ? OR first_name LIKE ? OR last_name LIKE ? ORDER BY id DESC",
                (q, q, q),
            )
        else:
            cursor.execute("SELECT * FROM clients ORDER BY id DESC")
        rows = cursor.fetchall()
        conn.close()

        clients_table.rows.clear()
        for row in rows:
            clients_table.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row["id"]))),
                        ft.DataCell(ft.Text(row["first_name"])),
                        ft.DataCell(ft.Text(row["last_name"])),
                        ft.DataCell(ft.Text(row["phone"])),
                        ft.DataCell(ft.Text(row["address"] or "")),
                        ft.DataCell(
                            ft.Row([
                                ft.IconButton(
                                    "edit",
                                    icon_color="blue",
                                    tooltip="Editar",
                                    on_click=lambda e, r=row: open_edit_dialog(r),
                                ),
                                ft.IconButton(
                                    "delete",
                                    icon_color="red",
                                    tooltip="Eliminar",
                                    on_click=lambda e, r=row: request_delete_client(r),
                                ),
                            ])
                        ),
                    ]
                )
            )
        page.update()

    def request_delete_client(row):
        def do_delete():
            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                cursor.execute("DELETE FROM clients WHERE id = ?", (row["id"],))
                conn.commit()
                load_clients(search_field.value)
                show_snack(page, "Cliente eliminado")
            except Exception as ex:
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        confirm_delete_dialog(
            page,
            "Eliminar Cliente",
            f"¿Seguro que deseas eliminar a {row['first_name']} {row['last_name']}?",
            do_delete,
        )

    first_name = ft.TextField(
        label="Nombre",
        autofocus=True,
        input_filter=ft.InputFilter(allow=True, regex_string=r"[^0-9]"),
    )
    last_name = ft.TextField(
        label="Apellido",
        input_filter=ft.InputFilter(allow=True, regex_string=r"[^0-9]"),
    )
    phone = ft.TextField(
        label="Teléfono",
        input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9]"),
    )
    address = ft.TextField(label="Dirección", multiline=True)

    current_client_id = None

    def save_client(e=None):
        fn = (first_name.value or "").strip()
        ln = (last_name.value or "").strip()
        ph = (phone.value or "").strip()
        addr = (address.value or "").strip()

        if not fn or not ln or not ph:
            show_snack(page, "Nombre, Apellido y Teléfono son obligatorios.", is_error=True)
            return
        if len(ph) < 7:
            show_snack(page, "Ingresa un número de teléfono válido (al menos 7 dígitos).", is_error=True)
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            if current_client_id is None:
                cursor.execute(
                    "INSERT INTO clients (first_name, last_name, phone, address) VALUES (?, ?, ?, ?)",
                    (fn, ln, ph, addr),
                )
                msg = "Cliente registrado"
            else:
                cursor.execute(
                    "UPDATE clients SET first_name=?, last_name=?, phone=?, address=? WHERE id=?",
                    (fn, ln, ph, addr, current_client_id),
                )
                msg = "Cliente actualizado"
            conn.commit()
            page.close(dialog)
            load_clients(search_field.value)
            show_snack(page, msg)
        except Exception as ex:
            show_snack(page, format_db_error(ex), is_error=True)
        finally:
            conn.close()

    first_name.on_submit = lambda e: safe_focus(last_name)
    last_name.on_submit = lambda e: safe_focus(phone)
    phone.on_submit = save_client

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Registrar Cliente"),
        content=ft.Column([first_name, last_name, phone, address], tight=True, width=380),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(dialog)),
            ft.ElevatedButton("Guardar", on_click=save_client),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def open_edit_dialog(row):
        nonlocal current_client_id
        current_client_id = row["id"]
        first_name.value = row["first_name"]
        last_name.value = row["last_name"]
        phone.value = row["phone"]
        address.value = row["address"] or ""
        dialog.title = ft.Text("Editar Cliente")
        page.open(dialog)

    def open_add_dialog(e):
        nonlocal current_client_id
        current_client_id = None
        first_name.value = ""
        last_name.value = ""
        phone.value = ""
        address.value = ""
        dialog.title = ft.Text("Registrar Cliente")
        page.open(dialog)

    search_field.on_change = lambda e: load_clients(search_field.value)
    search_field.on_submit = lambda e: load_clients(search_field.value)

    load_clients()

    return ft.Container(
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de Clientes", size=30, weight=ft.FontWeight.BOLD),
                        ft.ElevatedButton(
                            "Nuevo Cliente",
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
                    content=clients_table,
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
