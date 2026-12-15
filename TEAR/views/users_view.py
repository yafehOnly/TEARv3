import flet as ft
from database import format_db_error, get_db_connection, hash_password
from utils.ui_helpers import confirm_delete_dialog, safe_focus, show_snack


def UsersView(page: ft.Page):
    search_field = ft.TextField(label="Buscar por usuario o nombre", suffix_icon="search", width=300)

    users_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Usuario")),
            ft.DataColumn(ft.Text("Nombre Completo")),
            ft.DataColumn(ft.Text("Rol")),
            ft.DataColumn(ft.Text("Técnico Vinculado")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
    )

    def load_users(search_query=None):
        conn = get_db_connection()
        cursor = conn.cursor()
        base_query = """
            SELECT u.id, u.username, u.role, u.full_name,
                   t.id AS technician_id, t.first_name AS tech_first, t.last_name AS tech_last
            FROM users u
            LEFT JOIN technicians t ON t.user_id = u.id
        """
        if search_query and search_query.strip():
            q = f"%{search_query.strip()}%"
            cursor.execute(
                base_query + " WHERE u.username LIKE ? OR u.full_name LIKE ? ORDER BY u.id",
                (q, q),
            )
        else:
            cursor.execute(base_query + " ORDER BY u.id")
        rows = cursor.fetchall()
        conn.close()

        users_table.rows.clear()
        for row in rows:
            role_label = "Administrador" if row["role"] == "admin" else "Técnico"
            tech_name = f"{row['tech_first']} {row['tech_last']}" if row["technician_id"] else "—"
            users_table.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row["id"]))),
                        ft.DataCell(ft.Text(row["username"])),
                        ft.DataCell(ft.Text(row["full_name"])),
                        ft.DataCell(
                            ft.Container(
                                content=ft.Text(role_label, color="white", size=12),
                                bgcolor="blue700" if row["role"] == "admin" else "grey700",
                                padding=ft.padding.symmetric(horizontal=8, vertical=4),
                                border_radius=6,
                            )
                        ),
                        ft.DataCell(ft.Text(tech_name, color="amber300" if row["technician_id"] else "grey500")),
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
                                    on_click=lambda e, r=row: request_delete_user(r),
                                ),
                            ])
                        ),
                    ]
                )
            )
        page.update()

    def request_delete_user(row):
        current_user_id = page.session.get("user_id")
        if row["id"] == current_user_id:
            show_snack(page, "No puedes eliminar tu propio usuario activo.", is_error=True)
            return

        def do_delete():
            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                if row["role"] == "admin":
                    cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
                    if cursor.fetchone()[0] <= 1:
                        show_snack(page, "Debe existir al menos un administrador en el sistema.", is_error=True)
                        return
                cursor.execute("UPDATE technicians SET user_id = NULL WHERE user_id = ?", (row["id"],))
                cursor.execute("DELETE FROM users WHERE id = ?", (row["id"],))
                conn.commit()
                load_users(search_field.value)
                show_snack(page, "Usuario eliminado exitosamente")
            except Exception as ex:
                conn.rollback()
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        extra_msg = " También se desvinculará de su perfil de técnico." if row["technician_id"] else ""
        confirm_delete_dialog(
            page,
            "Eliminar Usuario",
            f"¿Seguro que deseas eliminar al usuario '{row['username']}'?{extra_msg}",
            do_delete,
        )

    def open_user_dialog(existing_row=None):
        is_edit = existing_row is not None
        username_field = ft.TextField(
            label="Usuario",
            value=existing_row["username"] if is_edit else "",
            autofocus=True,
        )
        password_field = ft.TextField(
            label="Nueva Contraseña (opcional)" if is_edit else "Contraseña",
            password=True,
            can_reveal_password=True,
        )
        fullname_field = ft.TextField(
            label="Nombre Completo",
            value=existing_row["full_name"] if is_edit else "",
            input_filter=ft.InputFilter(allow=True, regex_string=r"[^0-9]"),
        )
        role_dropdown = ft.Dropdown(
            label="Rol",
            value=existing_row["role"] if is_edit else "technician",
            options=[
                ft.dropdown.Option("admin", "Administrador"),
                ft.dropdown.Option("technician", "Técnico"),
            ],
        )
        create_tech_checkbox = ft.Checkbox(
            label="Crear perfil en catálogo de Técnicos",
            value=not is_edit,
            visible=(not is_edit and role_dropdown.value == "technician"),
        )
        tech_phone_field = ft.TextField(
            label="Teléfono del técnico",
            visible=create_tech_checkbox.visible,
            input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9]"),
        )

        def on_role_or_check_change(ev):
            if not is_edit:
                is_tech = role_dropdown.value == "technician"
                create_tech_checkbox.visible = is_tech
                tech_phone_field.visible = is_tech and bool(create_tech_checkbox.value)
                page.update()

        role_dropdown.on_change = on_role_or_check_change
        create_tech_checkbox.on_change = on_role_or_check_change

        def save_user(ev=None):
            username = (username_field.value or "").strip()
            fullname = (fullname_field.value or "").strip()
            password = password_field.value or ""
            role = role_dropdown.value

            if not username or not fullname or not role:
                show_snack(page, "Usuario, Nombre Completo y Rol son obligatorios.", is_error=True)
                return
            if not is_edit and not password:
                show_snack(page, "La contraseña es obligatoria para nuevos usuarios.", is_error=True)
                return
            if password and len(password) < 6:
                show_snack(page, "La contraseña debe tener al menos 6 caracteres.", is_error=True)
                return

            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                if is_edit:
                    if existing_row["role"] == "admin" and role != "admin":
                        cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
                        if cursor.fetchone()[0] <= 1:
                            show_snack(page, "Debe existir al menos un administrador en el sistema.", is_error=True)
                            return
                    if password:
                        cursor.execute(
                            "UPDATE users SET username = ?, password_hash = ?, role = ?, full_name = ? WHERE id = ?",
                            (username, hash_password(password), role, fullname, existing_row["id"]),
                        )
                    else:
                        cursor.execute(
                            "UPDATE users SET username = ?, role = ?, full_name = ? WHERE id = ?",
                            (username, role, fullname, existing_row["id"]),
                        )
                    if existing_row["id"] == page.session.get("user_id"):
                        page.session.set("full_name", fullname)
                        page.session.set("role", role)
                        page.session.set("username", username)
                else:
                    cursor.execute(
                        "INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)",
                        (username, hash_password(password), role, fullname),
                    )
                    new_user_id = cursor.lastrowid
                    if role == "technician" and create_tech_checkbox.value:
                        parts = fullname.split(None, 1)
                        t_first = parts[0]
                        t_last = parts[1] if len(parts) > 1 else ""
                        t_phone = (tech_phone_field.value or "").strip()
                        cursor.execute(
                            "INSERT INTO technicians (first_name, last_name, phone, user_id) VALUES (?, ?, ?, ?)",
                            (t_first, t_last, t_phone, new_user_id),
                        )
                conn.commit()
                page.close(dlg)
                load_users(search_field.value)
                show_snack(page, "Usuario actualizado exitosamente" if is_edit else "Usuario registrado exitosamente")
            except Exception as ex:
                conn.rollback()
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        username_field.on_submit = lambda ev: safe_focus(password_field)
        password_field.on_submit = lambda ev: safe_focus(fullname_field)
        fullname_field.on_submit = save_user
        tech_phone_field.on_submit = save_user

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Editar Usuario" if is_edit else "Registrar Usuario"),
            content=ft.Column(
                [username_field, password_field, fullname_field, role_dropdown, create_tech_checkbox, tech_phone_field],
                tight=True,
                width=380,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda ev: page.close(dlg)),
                ft.ElevatedButton("Guardar", on_click=save_user),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        page.open(dlg)

    def open_add_dialog(e):
        open_user_dialog(None)

    def open_edit_dialog(row):
        open_user_dialog(row)

    search_field.on_change = lambda e: load_users(search_field.value)
    search_field.on_submit = lambda e: load_users(search_field.value)

    load_users()

    return ft.Container(
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de Usuarios", size=30, weight=ft.FontWeight.BOLD),
                        ft.ElevatedButton(
                            "Nuevo Usuario",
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
                    content=users_table,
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
