import flet as ft
from database import get_db_connection, hash_password, verify_password
from utils.ui_helpers import safe_focus, show_snack


def Sidebar(page: ft.Page, on_nav_change):
    user_role = page.session.get("role") or "technician"
    full_name = page.session.get("full_name") or "Usuario"
    current_route = page.route

    def open_change_password_dialog(e):
        current_pw = ft.TextField(label="Contraseña actual", password=True, can_reveal_password=True, autofocus=True)
        new_pw = ft.TextField(label="Nueva contraseña", password=True, can_reveal_password=True)
        confirm_pw = ft.TextField(label="Confirmar nueva contraseña", password=True, can_reveal_password=True)

        def save_password(ev):
            if not current_pw.value or not new_pw.value or not confirm_pw.value:
                show_snack(page, "Todos los campos son obligatorios", is_error=True)
                return
            if len(new_pw.value) < 6:
                show_snack(page, "La nueva contraseña debe tener al menos 6 caracteres", is_error=True)
                return
            if new_pw.value != confirm_pw.value:
                show_snack(page, "Las contraseñas nuevas no coinciden", is_error=True)
                return

            user_id = page.session.get("user_id")
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,))
            row = cursor.fetchone()
            if not row:
                conn.close()
                show_snack(page, "Usuario no encontrado", is_error=True)
                return

            valid, _ = verify_password(current_pw.value, row["password_hash"])
            if not valid:
                conn.close()
                show_snack(page, "La contraseña actual es incorrecta", is_error=True)
                return

            cursor.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new_pw.value), user_id))
            conn.commit()
            conn.close()
            page.close(dlg)
            show_snack(page, "Contraseña actualizada correctamente")

        current_pw.on_submit = lambda ev: safe_focus(new_pw)
        new_pw.on_submit = lambda ev: safe_focus(confirm_pw)
        confirm_pw.on_submit = save_password

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Cambiar Contraseña"),
            content=ft.Column([current_pw, new_pw, confirm_pw], tight=True, width=320),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda ev: page.close(dlg)),
                ft.ElevatedButton("Actualizar", on_click=save_password),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        page.open(dlg)

    def create_nav_button(text, icon, route, is_logout=False):
        is_active = current_route == route and not is_logout
        return ft.Container(
            content=ft.Row(
                [
                    ft.Icon(
                        icon,
                        color="red400" if is_logout else ("black" if is_active else "amber400"),
                        size=20,
                    ),
                    ft.Text(
                        text,
                        color="black" if is_active else "white",
                        size=14,
                        weight=ft.FontWeight.BOLD if is_active else ft.FontWeight.W_500,
                    ),
                ],
                spacing=15,
            ),
            padding=ft.padding.symmetric(horizontal=16, vertical=11),
            border_radius=10,
            ink=True,
            on_click=lambda e: on_nav_change(route),
            bgcolor="amber400" if is_active else "transparent",
        )

    nav_items = [
        create_nav_button("Dashboard", "dashboard", "/dashboard"),
        create_nav_button("Clientes", "people", "/clients"),
        create_nav_button("Automóviles", "directions_car", "/vehicles"),
    ]

    if user_role == "admin":
        nav_items.append(create_nav_button("Servicios", "build", "/services"))

    nav_items.append(create_nav_button("Refacciones", "settings", "/parts"))

    if user_role == "admin":
        nav_items.append(create_nav_button("Técnicos", "person", "/technicians"))

    nav_items.extend([
        create_nav_button("Reparaciones", "car_repair", "/repairs"),
        create_nav_button("Facturas", "receipt", "/invoices"),
    ])

    if user_role == "admin":
        nav_items.append(create_nav_button("Finanzas", "attach_money", "/finances"))

    nav_items.append(create_nav_button("Herramientas", "construction", "/tools"))

    if user_role == "admin":
        nav_items.append(create_nav_button("Usuarios", "supervised_user_circle", "/users"))

    role_label = "Administrador" if user_role == "admin" else "Técnico"

    return ft.Container(
        width=260,
        gradient=ft.LinearGradient(
            begin=ft.alignment.top_left,
            end=ft.alignment.bottom_right,
            colors=["grey900", "black"],
        ),
        padding=10,
        content=ft.Column(
            controls=[
                ft.Container(
                    content=ft.Column([
                        ft.Icon("auto_fix_high", size=38, color="amber"),
                        ft.Text("TEAR", size=28, weight=ft.FontWeight.BOLD, color="white"),
                        ft.Text("Taller Reyes", size=13, color="grey400"),
                        ft.Container(
                            content=ft.Text(f"{full_name} ({role_label})", size=11, color="amber200", text_align=ft.TextAlign.CENTER),
                            padding=ft.padding.symmetric(horizontal=8, vertical=4),
                            border_radius=8,
                            bgcolor="grey800",
                            margin=ft.margin.only(top=6),
                        ),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2),
                    padding=ft.padding.symmetric(vertical=16),
                    alignment=ft.alignment.center,
                ),
                ft.Divider(color="grey800", height=1),
                ft.Column(
                    controls=nav_items,
                    spacing=4,
                    scroll=ft.ScrollMode.AUTO,
                    expand=True,
                ),
                ft.Divider(color="grey800", height=1),
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon("lock_reset", color="grey300", size=20),
                            ft.Text("Cambiar Contraseña", color="grey200", size=13),
                        ],
                        spacing=15,
                    ),
                    padding=ft.padding.symmetric(horizontal=16, vertical=10),
                    border_radius=10,
                    ink=True,
                    on_click=open_change_password_dialog,
                ),
                create_nav_button("Cerrar Sesión", "logout", "/", is_logout=True),
            ],
            spacing=6,
            expand=True,
        ),
    )
