import flet as ft
from database import format_db_error, get_db_connection, hash_password
from utils.ui_helpers import confirm_delete_dialog, safe_focus, show_snack


def TechniciansView(page: ft.Page):
    search_field = ft.TextField(label="Buscar técnico o usuario", suffix_icon="search", width=320)

    technicians_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Nombre")),
            ft.DataColumn(ft.Text("Apellido")),
            ft.DataColumn(ft.Text("Teléfono")),
            ft.DataColumn(ft.Text("Usuario Vinculado")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
    )

    def load_technicians(search_query=None):
        conn = get_db_connection()
        cursor = conn.cursor()
        base_query = """
            SELECT t.*, u.username
            FROM technicians t
            LEFT JOIN users u ON t.user_id = u.id
        """
        if search_query and search_query.strip():
            q = f"%{search_query.strip()}%"
            cursor.execute(
                base_query + " WHERE t.first_name LIKE ? OR t.last_name LIKE ? OR t.phone LIKE ? OR u.username LIKE ? ORDER BY t.id DESC",
                (q, q, q, q),
            )
        else:
            cursor.execute(base_query + " ORDER BY t.id DESC")
        rows = cursor.fetchall()
        conn.close()

        technicians_table.rows.clear()
        for row in rows:
            username = row["username"]
            user_badge = (
                ft.Container(
                    content=ft.Text(f"@{username}", color="white", size=12),
                    bgcolor="blue700",
                    padding=ft.padding.symmetric(horizontal=8, vertical=4),
                    border_radius=6,
                )
                if username
                else ft.Text("Sin vincular", color="grey500", italic=True)
            )
            technicians_table.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row["id"]))),
                        ft.DataCell(ft.Text(row["first_name"])),
                        ft.DataCell(ft.Text(row["last_name"])),
                        ft.DataCell(ft.Text(row["phone"] or "")),
                        ft.DataCell(user_badge),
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
                                    on_click=lambda e, r=row: request_delete_technician(r),
                                ),
                            ])
                        ),
                    ]
                )
            )
        page.update()

    def request_delete_technician(row):
        def do_delete():
            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                cursor.execute("DELETE FROM technicians WHERE id = ?", (row["id"],))
                conn.commit()
                load_technicians(search_field.value)
                show_snack(page, "Técnico eliminado")
            except Exception as ex:
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        confirm_delete_dialog(
            page,
            "Eliminar Técnico",
            f"¿Seguro que deseas eliminar al técnico {row['first_name']} {row['last_name']}?",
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
    user_dropdown = ft.Dropdown(label="Usuario del sistema vinculado")
    new_username = ft.TextField(label="Nuevo usuario", visible=False)
    new_password = ft.TextField(label="Contraseña del nuevo usuario", password=True, can_reveal_password=True, visible=False)

    current_tech_id = None

    def load_user_options(current_user_id=None):
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT u.id, u.username, u.full_name, u.role
            FROM users u
            WHERE u.id NOT IN (
                SELECT user_id FROM technicians WHERE user_id IS NOT NULL AND id != ?
            )
            ORDER BY u.role DESC, u.full_name ASC
            """,
            (current_tech_id or -1,),
        )
        users = cursor.fetchall()
        conn.close()

        options = [
            ft.dropdown.Option("", "Sin vincular"),
            ft.dropdown.Option("__NEW__", "+ Crear nuevo usuario automáticamente"),
        ]
        for u in users:
            role_txt = "Técnico" if u["role"] == "technician" else "Admin"
            options.append(ft.dropdown.Option(str(u["id"]), f"{u['full_name']} (@{u['username']} - {role_txt})"))
        user_dropdown.options = options
        user_dropdown.value = str(current_user_id) if current_user_id else ""

    def on_user_dropdown_change(e):
        is_new = user_dropdown.value == "__NEW__"
        new_username.visible = is_new
        new_password.visible = is_new
        if is_new and not new_username.value and first_name.value:
            new_username.value = first_name.value.strip().lower().split()[0]
        page.update()

    user_dropdown.on_change = on_user_dropdown_change

    def save_technician(e=None):
        fn = (first_name.value or "").strip()
        ln = (last_name.value or "").strip()
        ph = (phone.value or "").strip()

        if not fn or not ln:
            show_snack(page, "Nombre y Apellido son obligatorios.", is_error=True)
            return

        selected_user = user_dropdown.value or ""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            linked_user_id = None
            if selected_user == "__NEW__":
                uname = (new_username.value or "").strip()
                upass = new_password.value or ""
                if not uname or not upass:
                    show_snack(page, "Ingresa usuario y contraseña para la cuenta nueva.", is_error=True)
                    return
                if len(upass) < 6:
                    show_snack(page, "La contraseña debe tener al menos 6 caracteres.", is_error=True)
                    return
                cursor.execute(
                    "INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, 'technician', ?)",
                    (uname, hash_password(upass), f"{fn} {ln}"),
                )
                linked_user_id = cursor.lastrowid
            elif selected_user:
                linked_user_id = int(selected_user)

            if current_tech_id is None:
                cursor.execute(
                    "INSERT INTO technicians (first_name, last_name, phone, user_id) VALUES (?, ?, ?, ?)",
                    (fn, ln, ph, linked_user_id),
                )
                msg = "Técnico registrado"
            else:
                cursor.execute(
                    "UPDATE technicians SET first_name=?, last_name=?, phone=?, user_id=? WHERE id=?",
                    (fn, ln, ph, linked_user_id, current_tech_id),
                )
                msg = "Técnico actualizado"
            conn.commit()
            page.close(dialog)
            load_technicians(search_field.value)
            show_snack(page, msg)
        except Exception as ex:
            conn.rollback()
            show_snack(page, format_db_error(ex), is_error=True)
        finally:
            conn.close()

    first_name.on_submit = lambda e: safe_focus(last_name)
    last_name.on_submit = lambda e: safe_focus(phone)
    phone.on_submit = save_technician
    new_username.on_submit = lambda e: safe_focus(new_password)
    new_password.on_submit = save_technician

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Registrar Técnico"),
        content=ft.Column([first_name, last_name, phone, user_dropdown, new_username, new_password], tight=True, width=400),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(dialog)),
            ft.ElevatedButton("Guardar", on_click=save_technician),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def open_edit_dialog(row):
        nonlocal current_tech_id
        current_tech_id = row["id"]
        first_name.value = row["first_name"]
        last_name.value = row["last_name"]
        phone.value = row["phone"] or ""
        new_username.value = ""
        new_password.value = ""
        new_username.visible = False
        new_password.visible = False
        load_user_options(row["user_id"])
        dialog.title = ft.Text("Editar Técnico")
        page.open(dialog)

    def open_add_dialog(e):
        nonlocal current_tech_id
        current_tech_id = None
        first_name.value = ""
        last_name.value = ""
        phone.value = ""
        new_username.value = ""
        new_password.value = ""
        new_username.visible = False
        new_password.visible = False
        load_user_options(None)
        dialog.title = ft.Text("Registrar Técnico")
        page.open(dialog)

    search_field.on_change = lambda e: load_technicians(search_field.value)
    search_field.on_submit = lambda e: load_technicians(search_field.value)

    load_technicians()

    return ft.Container(
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de Técnicos", size=30, weight=ft.FontWeight.BOLD),
                        ft.ElevatedButton(
                            "Nuevo Técnico",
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
                    content=technicians_table,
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
