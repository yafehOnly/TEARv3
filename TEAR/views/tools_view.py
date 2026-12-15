import flet as ft
from database import format_db_error, get_db_connection
from utils.ui_helpers import confirm_delete_dialog, parse_number, safe_focus, show_snack


def ToolsView(page: ft.Page):
    search_field = ft.TextField(label="Buscar herramienta", suffix_icon="search", width=300)

    tools_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Nombre")),
            ft.DataColumn(ft.Text("Descripción")),
            ft.DataColumn(ft.Text("Cantidad")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
    )

    def load_tools(search_query=None):
        conn = get_db_connection()
        cursor = conn.cursor()
        if search_query and search_query.strip():
            q = f"%{search_query.strip()}%"
            cursor.execute("SELECT * FROM tools WHERE name LIKE ? OR description LIKE ? ORDER BY id DESC", (q, q))
        else:
            cursor.execute("SELECT * FROM tools ORDER BY id DESC")
        rows = cursor.fetchall()
        conn.close()

        tools_table.rows.clear()
        for row in rows:
            tools_table.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row["id"]))),
                        ft.DataCell(ft.Text(row["name"])),
                        ft.DataCell(ft.Text(row["description"] or "")),
                        ft.DataCell(ft.Text(str(row["quantity"]))),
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
                                    on_click=lambda e, r=row: request_delete_tool(r),
                                ),
                            ])
                        ),
                    ]
                )
            )
        page.update()

    def request_delete_tool(row):
        def do_delete():
            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                cursor.execute("DELETE FROM tools WHERE id = ?", (row["id"],))
                conn.commit()
                load_tools(search_field.value)
                show_snack(page, "Herramienta eliminada")
            except Exception as ex:
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        confirm_delete_dialog(
            page,
            "Eliminar Herramienta",
            f"¿Seguro que deseas eliminar la herramienta '{row['name']}'?",
            do_delete,
        )

    name = ft.TextField(label="Nombre de la Herramienta", autofocus=True)
    description = ft.TextField(label="Descripción", multiline=True)
    quantity = ft.TextField(label="Cantidad", input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9]"))

    current_tool_id = None

    def save_tool(e=None):
        tool_name = (name.value or "").strip()
        tool_desc = (description.value or "").strip()
        if not tool_name:
            show_snack(page, "El nombre es obligatorio.", is_error=True)
            return

        try:
            qty_val = parse_number(quantity.value or "1", "Cantidad", as_int=True, min_value=0, allow_zero=True)
        except ValueError as err:
            show_snack(page, str(err), is_error=True)
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            if current_tool_id is None:
                cursor.execute(
                    "INSERT INTO tools (name, description, quantity) VALUES (?, ?, ?)",
                    (tool_name, tool_desc, qty_val),
                )
                msg = "Herramienta registrada"
            else:
                cursor.execute(
                    "UPDATE tools SET name=?, description=?, quantity=? WHERE id=?",
                    (tool_name, tool_desc, qty_val, current_tool_id),
                )
                msg = "Herramienta actualizada"
            conn.commit()
            page.close(dialog)
            load_tools(search_field.value)
            show_snack(page, msg)
        except Exception as ex:
            show_snack(page, format_db_error(ex), is_error=True)
        finally:
            conn.close()

    name.on_submit = lambda e: safe_focus(quantity)
    quantity.on_submit = save_tool

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Registrar Herramienta"),
        content=ft.Column([name, description, quantity], tight=True, width=360),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(dialog)),
            ft.ElevatedButton("Guardar", on_click=save_tool),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def open_edit_dialog(row):
        nonlocal current_tool_id
        current_tool_id = row["id"]
        name.value = row["name"]
        description.value = row["description"] or ""
        quantity.value = str(row["quantity"])
        dialog.title = ft.Text("Editar Herramienta")
        page.open(dialog)

    def open_add_dialog(e):
        nonlocal current_tool_id
        current_tool_id = None
        name.value = ""
        description.value = ""
        quantity.value = "1"
        dialog.title = ft.Text("Registrar Herramienta")
        page.open(dialog)

    search_field.on_change = lambda e: load_tools(search_field.value)
    search_field.on_submit = lambda e: load_tools(search_field.value)

    load_tools()

    return ft.Container(
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de Herramientas", size=30, weight=ft.FontWeight.BOLD),
                        ft.ElevatedButton(
                            "Nueva Herramienta",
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
                    content=tools_table,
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
