import flet as ft
from database import format_db_error, get_db_connection
from utils.ui_helpers import confirm_delete_dialog, parse_number, safe_focus, show_snack


def PartsView(page: ft.Page):
    search_field = ft.TextField(label="Buscar refacción", suffix_icon="search", width=300)

    parts_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Nombre")),
            ft.DataColumn(ft.Text("Stock")),
            ft.DataColumn(ft.Text("Precio Base")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
    )

    def load_parts(search_query=None):
        conn = get_db_connection()
        cursor = conn.cursor()
        if search_query and search_query.strip():
            cursor.execute("SELECT * FROM parts WHERE name LIKE ? ORDER BY id DESC", (f"%{search_query.strip()}%",))
        else:
            cursor.execute("SELECT * FROM parts ORDER BY id DESC")
        rows = cursor.fetchall()
        conn.close()

        parts_table.rows.clear()
        for row in rows:
            stock_val = row["stock"] or 0
            stock_badge = ft.Container(
                content=ft.Text(str(stock_val), color="white" if stock_val <= 5 else None, weight=ft.FontWeight.BOLD if stock_val <= 5 else None),
                bgcolor="red700" if stock_val == 0 else ("orange700" if stock_val <= 5 else "transparent"),
                padding=ft.padding.symmetric(horizontal=8, vertical=4),
                border_radius=6,
            )
            parts_table.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row["id"]))),
                        ft.DataCell(ft.Text(row["name"])),
                        ft.DataCell(stock_badge),
                        ft.DataCell(ft.Text(f"${row['base_price']:.2f}")),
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
                                    on_click=lambda e, r=row: request_delete_part(r),
                                ),
                            ])
                        ),
                    ]
                )
            )
        page.update()

    def request_delete_part(row):
        def do_delete():
            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                cursor.execute("DELETE FROM parts WHERE id = ?", (row["id"],))
                conn.commit()
                load_parts(search_field.value)
                show_snack(page, "Refacción eliminada")
            except Exception as ex:
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        confirm_delete_dialog(
            page,
            "Eliminar Refacción",
            f"¿Seguro que deseas eliminar la refacción '{row['name']}'?",
            do_delete,
        )

    name = ft.TextField(label="Nombre de la Refacción", autofocus=True)
    stock = ft.TextField(label="Stock", input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9]"))
    base_price = ft.TextField(label="Precio Base", input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9.]"))

    current_part_id = None

    def save_part(e=None):
        part_name = (name.value or "").strip()
        if not part_name:
            show_snack(page, "El nombre de la refacción es obligatorio.", is_error=True)
            return

        try:
            stock_val = parse_number(stock.value or "0", "Stock", as_int=True, min_value=0, allow_zero=True)
            price_val = parse_number(base_price.value, "Precio Base", as_int=False, min_value=0.0, allow_zero=True)
        except ValueError as err:
            show_snack(page, str(err), is_error=True)
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            if current_part_id is None:
                cursor.execute(
                    "INSERT INTO parts (name, stock, base_price) VALUES (?, ?, ?)",
                    (part_name, stock_val, price_val),
                )
                msg = "Refacción registrada"
            else:
                cursor.execute(
                    "UPDATE parts SET name=?, stock=?, base_price=? WHERE id=?",
                    (part_name, stock_val, price_val, current_part_id),
                )
                msg = "Refacción actualizada"
            conn.commit()
            page.close(dialog)
            load_parts(search_field.value)
            show_snack(page, msg)
        except Exception as ex:
            show_snack(page, format_db_error(ex), is_error=True)
        finally:
            conn.close()

    name.on_submit = lambda e: safe_focus(stock)
    stock.on_submit = lambda e: safe_focus(base_price)
    base_price.on_submit = save_part

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Registrar Refacción"),
        content=ft.Column([name, stock, base_price], tight=True, width=360),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(dialog)),
            ft.ElevatedButton("Guardar", on_click=save_part),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def open_edit_dialog(row):
        nonlocal current_part_id
        current_part_id = row["id"]
        name.value = row["name"]
        stock.value = str(row["stock"])
        base_price.value = str(row["base_price"])
        dialog.title = ft.Text("Editar Refacción")
        page.open(dialog)

    def open_add_dialog(e):
        nonlocal current_part_id
        current_part_id = None
        name.value = ""
        stock.value = "0"
        base_price.value = ""
        dialog.title = ft.Text("Registrar Refacción")
        page.open(dialog)

    search_field.on_change = lambda e: load_parts(search_field.value)
    search_field.on_submit = lambda e: load_parts(search_field.value)

    load_parts()

    return ft.Container(
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de Refacciones", size=30, weight=ft.FontWeight.BOLD),
                        ft.ElevatedButton(
                            "Nueva Refacción",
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
                    content=parts_table,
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
