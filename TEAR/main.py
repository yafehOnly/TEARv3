import flet as ft
from database import ASSETS_DIR, get_db_connection, hash_password, init_db, verify_password
from components.sidebar import Sidebar
from utils.ui_helpers import safe_focus, show_snack
from views.dashboard_view import DashboardView
from views.users_view import UsersView
from views.clients_view import ClientsView
from views.vehicles_view import VehiclesView
from views.services_view import ServicesView
from views.parts_view import PartsView
from views.technicians_view import TechniciansView
from views.tools_view import ToolsView
from views.repairs_view import RepairsView
from views.invoices_view import InvoicesView
from views.finances_view import FinancesView


def main(page: ft.Page):
    # Initialize Database
    init_db()

    # Page configuration for Flet 0.28.3
    page.title = "TEAR - Taller Eléctrico Automotriz Reyes"
    page.padding = 0
    page.window.min_width = 1000
    page.window.min_height = 700
    page.window.width = 1200
    page.window.height = 800

    # Custom Theme Colors (Flet 0.28.3 compatible)
    page.theme = ft.Theme(
        color_scheme=ft.ColorScheme(
            primary="amber",
            primary_container="amber900",
            secondary="blue",
            background="grey900",
            surface="grey800",
            surface_variant="grey800",
        )
    )

    def clear_session():
        for key in ("user_id", "role", "full_name", "username"):
            if page.session.contains_key(key):
                page.session.remove(key)

    def navigate(route):
        if route == "/":
            clear_session()
        page.go(route)

    def login(e, username_field, password_field):
        username = (username_field.value or "").strip()
        password = password_field.value or ""

        if not username or not password:
            show_snack(page, "Ingresa usuario y contraseña", is_error=True)
            if not username:
                safe_focus(username_field)
            else:
                safe_focus(password_field)
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()

        if user:
            is_valid, needs_rehash = verify_password(password, user["password_hash"])
        else:
            is_valid, needs_rehash = False, False

        if is_valid and needs_rehash:
            cursor.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), user["id"]))
            conn.commit()

        conn.close()

        if is_valid and user:
            page.session.set("user_id", user["id"])
            page.session.set("role", user["role"])
            page.session.set("full_name", user["full_name"])
            page.session.set("username", user["username"])
            page.go("/dashboard")
        else:
            show_snack(page, "Credenciales incorrectas", is_error=True)
            password_field.value = ""
            safe_focus(password_field)
            page.update()

    def route_change(route):
        page.views.clear()

        if page.route == "/":
            clear_session()

            password_field = ft.TextField(
                label="Contraseña",
                password=True,
                can_reveal_password=True,
                width=300,
                prefix_icon="lock",
            )
            username_field = ft.TextField(
                label="Usuario",
                width=300,
                autofocus=True,
                prefix_icon="person",
                on_submit=lambda e: login(e, username_field, password_field) if password_field.value else safe_focus(password_field),
            )
            password_field.on_submit = lambda e: login(e, username_field, password_field)

            page.views.append(
                ft.View(
                    "/",
                    [
                        ft.Container(
                            content=ft.Container(
                                width=380,
                                padding=35,
                                border_radius=16,
                                bgcolor="grey800",
                                border=ft.border.all(1, "grey700"),
                                content=ft.Column(
                                    [
                                        ft.Icon("auto_fix_high", size=48, color="amber"),
                                        ft.Text("TEAR", size=40, weight=ft.FontWeight.BOLD, color="primary"),
                                        ft.Text(
                                            "Sistema de Gestión del Taller Eléctrico Automotriz Reyes",
                                            size=14,
                                            color="grey300",
                                            text_align=ft.TextAlign.CENTER,
                                        ),
                                        ft.Container(height=15),
                                        username_field,
                                        password_field,
                                        ft.Container(height=15),
                                        ft.ElevatedButton(
                                            "Iniciar Sesión",
                                            icon="login",
                                            on_click=lambda e: login(e, username_field, password_field),
                                            width=300,
                                            height=48,
                                            bgcolor="primary",
                                            color="black",
                                        ),
                                    ],
                                    alignment=ft.MainAxisAlignment.CENTER,
                                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                    spacing=12,
                                    tight=True,
                                ),
                            ),
                            alignment=ft.alignment.center,
                            expand=True,
                            bgcolor="background",
                        )
                    ],
                    padding=0,
                )
            )
        else:
            # Check if user is logged in
            if not page.session.get("user_id"):
                page.go("/")
                return

            user_role = page.session.get("role")
            restricted_routes = ["/services", "/finances", "/users", "/technicians"]

            if user_role != "admin" and page.route in restricted_routes:
                show_snack(page, "Acceso denegado: Solo administradores pueden acceder a esta sección", is_error=True)
                page.go("/dashboard")
                return

            # Main App Layout (Sidebar + Content)
            if page.route == "/dashboard":
                content = DashboardView(page)
            elif page.route == "/users":
                content = UsersView(page)
            elif page.route == "/clients":
                content = ClientsView(page)
            elif page.route == "/vehicles":
                content = VehiclesView(page)
            elif page.route == "/services":
                content = ServicesView(page)
            elif page.route == "/parts":
                content = PartsView(page)
            elif page.route == "/technicians":
                content = TechniciansView(page)
            elif page.route == "/tools":
                content = ToolsView(page)
            elif page.route == "/repairs":
                content = RepairsView(page)
            elif page.route == "/invoices":
                content = InvoicesView(page)
            elif page.route == "/finances":
                content = FinancesView(page)
            else:
                content = ft.Container(
                    padding=30,
                    content=ft.Text(f"Ruta no encontrada: {page.route}", size=18),
                )

            page.views.append(
                ft.View(
                    page.route,
                    [
                        ft.Row(
                            [
                                Sidebar(page, navigate),
                                ft.VerticalDivider(width=1),
                                ft.Container(content=content, expand=True, padding=0),
                            ],
                            expand=True,
                            spacing=0,
                            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                        )
                    ],
                    padding=0,
                    bgcolor="background",
                )
            )

        page.update()

    def view_pop(view):
        if len(page.views) > 0:
            page.views.pop()
        if len(page.views) > 0:
            top_view = page.views[-1]
            page.go(top_view.route)
        elif page.session.get("user_id"):
            page.go("/dashboard")
        else:
            page.go("/")

    page.on_route_change = route_change
    page.on_view_pop = view_pop
    page.go(page.route)


if __name__ == "__main__":
    init_db()
    ft.app(
        target=main,
        view=ft.AppView.FLET_APP,
        assets_dir=ASSETS_DIR,
    )
