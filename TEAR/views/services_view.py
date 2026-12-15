import flet as ft
from database import format_db_error, get_db_connection
from utils.ui_helpers import confirm_delete_dialog, parse_number, safe_focus, show_snack


def ServicesView(page: ft.Page):
    search_field = ft.TextField(label="Buscar servicio", suffix_icon="search", width=300)

    services_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Nombre")),
            ft.DataColumn(ft.Text("Descripción")),
            ft.DataColumn(ft.Text("Precio")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
    )

    def load_services(search_query=None):
        conn = get_db_connection()
        cursor = conn.cursor()
        if search_query and search_query.strip():
            q = f"%{search_query.strip()}%"
            cursor.execute("SELECT * FROM services WHERE name LIKE ? OR description LIKE ? ORDER BY id DESC", (q, q))
        else:
            cursor.execute("SELECT * FROM services ORDER BY id DESC")
        rows = cursor.fetchall()
        conn.close()

        services_table.rows.clear()
        for row in rows:
            services_table.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row["id"]))),
                        ft.DataCell(ft.Text(row["name"])),
                        ft.DataCell(ft.Text(row["description"] or "")),
                        ft.DataCell(ft.Text(f"${row['price']:.2f}")),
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
                                    on_click=lambda e, r=row: request_delete_service(r),
                                ),
                            ])
                        ),
                    ]
                )
            )
        page.update()

    def request_delete_service(row):
        def do_delete():
            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                cursor.execute("DELETE FROM services WHERE id = ?", (row["id"],))
                conn.commit()
                load_services(search_field.value)
                show_snack(page, "Servicio eliminado")
            except Exception as ex:
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        confirm_delete_dialog(
            page,
            "Eliminar Servicio",
            f"¿Seguro que deseas eliminar el servicio '{row['name']}'?",
            do_delete,
        )

    name = ft.TextField(label="Nombre del Servicio", autofocus=True)
    description = ft.TextField(label="Descripción", multiline=True)
    price = ft.TextField(label="Precio", input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9.]"))

    current_service_id = None

    def save_service(e=None):
        service_name = (name.value or "").strip()
        service_desc = (description.value or "").strip()
        if not service_name:
            show_snack(page, "El nombre del servicio es obligatorio.", is_error=True)
            return

        try:
            service_price = parse_number(price.value, "Precio", as_int=False, min_value=0.0, allow_zero=True)
        except ValueError as err:
            show_snack(page, str(err), is_error=True)
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            if current_service_id is None:
                cursor.execute(
                    "INSERT INTO services (name, description, price) VALUES (?, ?, ?)",
                    (service_name, service_desc, service_price),
                )
                msg = "Servicio registrado"
            else:
                cursor.execute(
                    "UPDATE services SET name=?, description=?, price=? WHERE id=?",
                    (service_name, service_desc, service_price, current_service_id),
                )
                msg = "Servicio actualizado"
            conn.commit()
            page.close(dialog)
            load_services(search_field.value)
            show_snack(page, msg)
        except Exception as ex:
            show_snack(page, format_db_error(ex), is_error=True)
        finally:
            conn.close()

    name.on_submit = lambda e: safe_focus(price)
    price.on_submit = save_service

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Registrar Servicio"),
        content=ft.Column([name, description, price], tight=True, width=380),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(dialog)),
            ft.ElevatedButton("Guardar", on_click=save_service),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def open_edit_dialog(row):
        nonlocal current_service_id
        current_service_id = row["id"]
        name.value = row["name"]
        description.value = row["description"] or ""
        price.value = str(row["price"])
        dialog.title = ft.Text("Editar Servicio")
        page.open(dialog)

    def open_add_dialog(e):
        nonlocal current_service_id
        current_service_id = None
        name.value = ""
        description.value = ""
        price.value = ""
        dialog.title = ft.Text("Registrar Servicio")
        page.open(dialog)

    search_field.on_change = lambda e: load_services(search_field.value)
    search_field.on_submit = lambda e: load_services(search_field.value)

    load_services()

    return ft.Container(
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de Servicios", size=30, weight=ft.FontWeight.BOLD),
                        ft.ElevatedButton(
                            "Nuevo Servicio",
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
                    content=services_table,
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
