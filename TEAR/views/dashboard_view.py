import flet as ft
from database import get_db_connection


def DashboardView(page: ft.Page):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM clients")
    clients_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM vehicles")
    vehicles_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM repairs WHERE status='En Proceso'")
    active_repairs_count = cursor.fetchone()[0]

    cursor.execute("SELECT SUM(amount) FROM transactions WHERE type='Income'")
    total_income = cursor.fetchone()[0] or 0.0

    cursor.execute(
        """
        SELECT strftime('%Y-%m', date) AS month, SUM(amount) AS total
        FROM transactions
        WHERE type='Income' AND date IS NOT NULL AND strftime('%Y-%m', date) IS NOT NULL
        GROUP BY month
        ORDER BY month DESC
        LIMIT 6
        """
    )
    chart_data = cursor.fetchall()

    cursor.execute(
        """
        SELECT r.id, v.brand, v.model, v.plate, t.first_name, t.last_name, r.start_date
        FROM repairs r
        JOIN vehicles v ON r.vehicle_id = v.id
        JOIN technicians t ON r.technician_id = t.id
        WHERE r.status = 'En Proceso'
        ORDER BY r.id DESC
        LIMIT 5
        """
    )
    active_repairs_list = cursor.fetchall()

    cursor.execute("SELECT name, stock FROM parts WHERE stock <= 5 ORDER BY stock ASC LIMIT 5")
    low_stock_parts = cursor.fetchall()

    conn.close()

    ordered_chart_data = list(reversed(chart_data))
    chart_groups = []
    for i, row in enumerate(ordered_chart_data):
        val = float(row["total"] or 0)
        chart_groups.append(
            ft.BarChartGroup(
                x=i,
                bar_rods=[
                    ft.BarChartRod(
                        from_y=0,
                        to_y=val,
                        width=24,
                        color="amber",
                        tooltip=f"{row['month']}: ${val:,.2f}",
                        border_radius=5,
                    )
                ],
            )
        )

    bottom_axis = ft.ChartAxis(
        labels=[
            ft.ChartAxisLabel(value=i, label=ft.Text(row["month"], size=10))
            for i, row in enumerate(ordered_chart_data)
        ]
    )

    max_chart_val = max((float(row["total"] or 0) for row in ordered_chart_data), default=0.0)
    chart_max_y = max_chart_val * 1.2 if max_chart_val > 0 else 1000

    active_repairs_controls = (
        [
            ft.ListTile(
                leading=ft.Icon("car_repair", color="orange"),
                title=ft.Text(f"#{r['id']} - {r['brand']} {r['model']} ({r['plate']})"),
                subtitle=ft.Text(f"Técnico: {r['first_name']} {r['last_name']} | Inicio: {r['start_date'] or '-'}"),
            )
            for r in active_repairs_list
        ]
        if active_repairs_list
        else [ft.Text("No hay reparaciones en proceso.", color="grey500")]
    )

    low_stock_controls = (
        [
            ft.ListTile(
                leading=ft.Icon("warning", color="red" if p["stock"] == 0 else "orange"),
                title=ft.Text(p["name"]),
                trailing=ft.Container(
                    content=ft.Text(f"Stock: {p['stock']}", color="white", size=12),
                    bgcolor="red700" if p["stock"] == 0 else "orange700",
                    padding=ft.padding.symmetric(horizontal=8, vertical=4),
                    border_radius=6,
                ),
            )
            for p in low_stock_parts
        ]
        if low_stock_parts
        else [ft.Text("Inventario saludable: no hay refacciones con bajo stock.", color="green400")]
    )

    return ft.Container(
        padding=30,
        content=ft.Column(
            [
                ft.Text("Dashboard", size=35, weight=ft.FontWeight.BOLD),
                ft.Text(f"Bienvenido, {page.session.get('full_name') or 'Usuario'}", size=16, color="grey400"),
                ft.Divider(height=25, color="transparent"),
                ft.Row(
                    [
                        _build_summary_card("Clientes", str(clients_count), "people", "blue"),
                        _build_summary_card("Autos", str(vehicles_count), "directions_car", "orange"),
                        _build_summary_card("En Proceso", str(active_repairs_count), "build_circle", "red"),
                        _build_summary_card("Ingresos", f"${total_income:,.2f}", "attach_money", "green"),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                    run_spacing=20,
                ),
                ft.Divider(height=25, color="transparent"),
                ft.Container(
                    padding=20,
                    bgcolor="surfacevariant",
                    border_radius=15,
                    content=ft.Column([
                        ft.Text("Ingresos Mensuales", size=20, weight=ft.FontWeight.BOLD),
                        ft.Container(height=15),
                        ft.BarChart(
                            bar_groups=chart_groups,
                            bottom_axis=bottom_axis,
                            left_axis=ft.ChartAxis(labels_size=50),
                            border=ft.border.all(1, "grey800"),
                            horizontal_grid_lines=ft.ChartGridLines(color="grey800", width=1, dash_pattern=[3, 3]),
                            tooltip_bgcolor="grey900",
                            max_y=chart_max_y,
                            height=260,
                        )
                        if ordered_chart_data
                        else ft.Text("No hay datos suficientes para mostrar el gráfico.", color="grey500"),
                    ]),
                ),
                ft.Divider(height=20, color="transparent"),
                ft.Row(
                    [
                        ft.Container(
                            expand=True,
                            padding=20,
                            bgcolor="surfacevariant",
                            border_radius=15,
                            content=ft.Column([
                                ft.Text("Reparaciones Activas", size=18, weight=ft.FontWeight.BOLD),
                                ft.Divider(color="grey800"),
                                *active_repairs_controls,
                            ]),
                        ),
                        ft.Container(
                            expand=True,
                            padding=20,
                            bgcolor="surfacevariant",
                            border_radius=15,
                            content=ft.Column([
                                ft.Text("Alertas de Inventario (Stock ≤ 5)", size=18, weight=ft.FontWeight.BOLD),
                                ft.Divider(color="grey800"),
                                *low_stock_controls,
                            ]),
                        ),
                    ],
                    spacing=20,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
            ],
            scroll=ft.ScrollMode.AUTO,
        ),
    )


def _build_summary_card(title, value, icon, color):
    return ft.Container(
        width=240,
        height=135,
        bgcolor="surfacevariant",
        border_radius=15,
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(icon, color=color, size=30),
                            padding=10,
                            bgcolor="grey900",
                            border_radius=10,
                        ),
                        ft.Text(title, size=14, weight=ft.FontWeight.W_500, color="grey400"),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Text(value, size=26, weight=ft.FontWeight.BOLD),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        animate=300,
    )
