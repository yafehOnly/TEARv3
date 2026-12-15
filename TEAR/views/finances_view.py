from datetime import datetime, timedelta
from functools import partial
import flet as ft
from database import REPORTS_DIR, format_db_error, get_db_connection
from utils.financial_report_generator import generate_financial_report
from utils.ui_helpers import confirm_delete_dialog, open_file_os, parse_number, safe_focus, show_snack, validate_date_str


def FinancesView(page: ft.Page):
    income_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("Fecha")),
            ft.DataColumn(ft.Text("Origen")),
            ft.DataColumn(ft.Text("Descripción")),
            ft.DataColumn(ft.Text("Monto")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
        heading_row_height=40,
        data_row_min_height=40,
        column_spacing=20,
    )

    expenses_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Fecha")),
            ft.DataColumn(ft.Text("Tipo Periodo")),
            ft.DataColumn(ft.Text("Descripción")),
            ft.DataColumn(ft.Text("Monto")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
    )

    invoices_income_text = ft.Text("$0.00", size=20, weight=ft.FontWeight.BOLD, color="amber")
    extra_income_text = ft.Text("$0.00", size=20, weight=ft.FontWeight.BOLD, color="green")
    expense_text = ft.Text("$0.00", size=20, weight=ft.FontWeight.BOLD, color="red")
    balance_text = ft.Text("$0.00", size=20, weight=ft.FontWeight.BOLD, color="blue")

    def load_data():
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM transactions WHERE type='Income' ORDER BY date DESC, id DESC")
        income_rows_data = [dict(row) for row in cursor.fetchall()]

        cursor.execute("SELECT * FROM expenses ORDER BY date DESC, id DESC")
        expense_rows_data = [dict(row) for row in cursor.fetchall()]
        conn.close()

        new_income_rows = []
        total_invoice_income = 0.0
        total_extra_income = 0.0

        for row in income_rows_data:
            amount = float(row["amount"])
            is_repair_linked = bool(row.get("related_repair_id"))
            if is_repair_linked:
                total_invoice_income += amount
                origin_badge = ft.Container(
                    content=ft.Text("Factura", size=11, color="white"),
                    bgcolor="blue700",
                    padding=ft.padding.symmetric(horizontal=8, vertical=3),
                    border_radius=5,
                )
                action_cell = ft.Icon("lock", color="grey500", size=18, tooltip="Ingreso vinculado a factura")
            else:
                total_extra_income += amount
                origin_badge = ft.Container(
                    content=ft.Text("Extra", size=11, color="white"),
                    bgcolor="green700",
                    padding=ft.padding.symmetric(horizontal=8, vertical=3),
                    border_radius=5,
                )
                action_cell = ft.IconButton(
                    "delete",
                    icon_color="red",
                    tooltip="Eliminar",
                    icon_size=20,
                    on_click=partial(request_delete_income, row["id"], row["description"] or ""),
                )

            new_income_rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(row["date"])),
                        ft.DataCell(origin_badge),
                        ft.DataCell(ft.Text(row["description"] or "")),
                        ft.DataCell(ft.Text(f"${amount:,.2f}")),
                        ft.DataCell(action_cell),
                    ]
                )
            )

        new_expense_rows = []
        total_expense = 0.0
        for row in expense_rows_data:
            amount = float(row["amount"])
            total_expense += amount
            new_expense_rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row["id"]))),
                        ft.DataCell(ft.Text(row["date"])),
                        ft.DataCell(ft.Text(row["period_type"])),
                        ft.DataCell(ft.Text(row["description"] or "")),
                        ft.DataCell(ft.Text(f"${amount:,.2f}")),
                        ft.DataCell(
                            ft.IconButton(
                                "delete",
                                icon_color="red",
                                tooltip="Eliminar",
                                on_click=partial(request_delete_expense, row["id"], row["description"] or ""),
                            )
                        ),
                    ]
                )
            )

        total_income = total_invoice_income + total_extra_income
        net_balance = total_income - total_expense

        income_table.rows = new_income_rows
        expenses_table.rows = new_expense_rows
        invoices_income_text.value = f"${total_invoice_income:,.2f}"
        extra_income_text.value = f"${total_extra_income:,.2f}"
        expense_text.value = f"${total_expense:,.2f}"
        balance_text.value = f"${net_balance:,.2f}"
        balance_text.color = "green" if net_balance >= 0 else "red"

    def request_delete_income(item_id, desc, e):
        def do_delete():
            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                cursor.execute("DELETE FROM transactions WHERE id = ? AND related_repair_id IS NULL", (item_id,))
                conn.commit()
                load_data()
                page.update()
                show_snack(page, "Ingreso extra eliminado")
            except Exception as ex:
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        confirm_delete_dialog(
            page,
            "Eliminar Ingreso",
            f"¿Seguro que deseas eliminar el ingreso '{desc}'?",
            do_delete,
        )

    def request_delete_expense(item_id, desc, e):
        def do_delete():
            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                cursor.execute("DELETE FROM expenses WHERE id = ?", (item_id,))
                conn.commit()
                load_data()
                page.update()
                show_snack(page, "Gasto eliminado")
            except Exception as ex:
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        confirm_delete_dialog(
            page,
            "Eliminar Gasto",
            f"¿Seguro que deseas eliminar el gasto '{desc}'?",
            do_delete,
        )

    # --- Add Income Dialog ---
    inc_amount_field = ft.TextField(
        label="Monto",
        autofocus=True,
        input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9.]"),
    )
    inc_desc_field = ft.TextField(label="Descripción", multiline=True)
    inc_date_field = ft.TextField(label="Fecha (YYYY-MM-DD)", value=datetime.now().strftime("%Y-%m-%d"))

    def add_income(e=None):
        desc = (inc_desc_field.value or "").strip()
        if not desc:
            show_snack(page, "La descripción es obligatoria.", is_error=True)
            return
        try:
            amt = parse_number(inc_amount_field.value, "Monto", as_int=False, min_value=0.0, allow_zero=False)
            dt = validate_date_str(inc_date_field.value, "Fecha")
        except ValueError as err:
            show_snack(page, str(err), is_error=True)
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO transactions (type, amount, description, date) VALUES (?, ?, ?, ?)",
                ("Income", amt, desc, dt),
            )
            conn.commit()
            inc_amount_field.value = ""
            inc_desc_field.value = ""
            page.close(income_dialog)
            load_data()
            page.update()
            show_snack(page, "Ingreso extra registrado")
        except Exception as ex:
            show_snack(page, format_db_error(ex), is_error=True)
        finally:
            conn.close()

    inc_amount_field.on_submit = lambda e: safe_focus(inc_date_field)
    inc_date_field.on_submit = add_income

    income_dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Registrar Ingreso Extra"),
        content=ft.Column([inc_amount_field, inc_desc_field, inc_date_field], tight=True, width=360),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(income_dialog)),
            ft.ElevatedButton("Guardar", on_click=add_income),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    # --- Expense Dialog ---
    exp_amount_field = ft.TextField(
        label="Monto",
        autofocus=True,
        input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9.]"),
    )
    exp_desc_field = ft.TextField(label="Descripción", multiline=True)
    exp_period_dropdown = ft.Dropdown(
        label="Tipo de Periodo",
        options=[
            ft.dropdown.Option("Semanal"),
            ft.dropdown.Option("Mensual"),
            ft.dropdown.Option("Único"),
        ],
        value="Único",
    )
    exp_date_field = ft.TextField(label="Fecha (YYYY-MM-DD)", value=datetime.now().strftime("%Y-%m-%d"))

    def add_expense(e=None):
        desc = (exp_desc_field.value or "").strip()
        if not desc:
            show_snack(page, "La descripción es obligatoria.", is_error=True)
            return
        try:
            amt = parse_number(exp_amount_field.value, "Monto", as_int=False, min_value=0.0, allow_zero=False)
            dt = validate_date_str(exp_date_field.value, "Fecha")
        except ValueError as err:
            show_snack(page, str(err), is_error=True)
            return

        period = exp_period_dropdown.value or "Único"
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO expenses (amount, period_type, description, date) VALUES (?, ?, ?, ?)",
                (amt, period, desc, dt),
            )
            conn.commit()
            exp_amount_field.value = ""
            exp_desc_field.value = ""
            page.close(expense_dialog)
            load_data()
            page.update()
            show_snack(page, "Gasto registrado")
        except Exception as ex:
            show_snack(page, format_db_error(ex), is_error=True)
        finally:
            conn.close()

    exp_amount_field.on_submit = lambda e: safe_focus(exp_date_field)
    exp_date_field.on_submit = add_expense

    expense_dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Registrar Gasto"),
        content=ft.Column([exp_amount_field, exp_period_dropdown, exp_desc_field, exp_date_field], tight=True, width=360),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(expense_dialog)),
            ft.ElevatedButton("Guardar", on_click=add_expense),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def open_income_dialog(e):
        inc_date_field.value = datetime.now().strftime("%Y-%m-%d")
        page.open(income_dialog)

    def open_expense_dialog(e):
        exp_date_field.value = datetime.now().strftime("%Y-%m-%d")
        page.open(expense_dialog)

    # --- Report Generation ---
    report_type_dropdown = ft.Dropdown(
        label="Tipo de Reporte",
        options=[ft.dropdown.Option("Semanal"), ft.dropdown.Option("Mensual")],
        value="Mensual",
    )

    report_month_dropdown = ft.Dropdown(
        label="Mes",
        options=[
            ft.dropdown.Option("01", "Enero"), ft.dropdown.Option("02", "Febrero"),
            ft.dropdown.Option("03", "Marzo"), ft.dropdown.Option("04", "Abril"),
            ft.dropdown.Option("05", "Mayo"), ft.dropdown.Option("06", "Junio"),
            ft.dropdown.Option("07", "Julio"), ft.dropdown.Option("08", "Agosto"),
            ft.dropdown.Option("09", "Septiembre"), ft.dropdown.Option("10", "Octubre"),
            ft.dropdown.Option("11", "Noviembre"), ft.dropdown.Option("12", "Diciembre"),
        ],
        value=datetime.now().strftime("%m"),
    )

    report_year_field = ft.TextField(
        label="Año",
        value=datetime.now().strftime("%Y"),
        width=120,
        input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9]"),
    )
    report_week_date = ft.TextField(
        label="Fecha de referencia (YYYY-MM-DD)",
        value=datetime.now().strftime("%Y-%m-%d"),
        visible=False,
    )

    def toggle_report_inputs(e):
        is_monthly = report_type_dropdown.value == "Mensual"
        report_month_dropdown.visible = is_monthly
        report_year_field.visible = is_monthly
        report_week_date.visible = not is_monthly
        page.update()

    report_type_dropdown.on_change = toggle_report_inputs

    def generate_report(e=None):
        report_type = report_type_dropdown.value

        if report_type == "Mensual":
            try:
                year_int = parse_number(report_year_field.value, "Año", as_int=True, min_value=2000, allow_zero=True)
                if year_int > 2100:
                    raise ValueError("Ingresa un año válido (2000-2100).")
                month = report_month_dropdown.value or "01"
                start_date = f"{year_int}-{month}-01"
                if month == "12":
                    end_date_obj = datetime(year_int + 1, 1, 1)
                else:
                    end_date_obj = datetime(year_int, int(month) + 1, 1)
                end_date = (end_date_obj - timedelta(days=1)).strftime("%Y-%m-%d")
                period_name = f"Mensual - {month}/{year_int}"
            except ValueError as err:
                show_snack(page, str(err), is_error=True)
                return
        else:
            try:
                valid_ref = validate_date_str(report_week_date.value, "Fecha de referencia")
                ref_date = datetime.strptime(valid_ref, "%Y-%m-%d")
                start_of_week = ref_date - timedelta(days=ref_date.weekday())
                end_of_week = start_of_week + timedelta(days=6)
                start_date = start_of_week.strftime("%Y-%m-%d")
                end_date = end_of_week.strftime("%Y-%m-%d")
                period_name = f"Semanal ({start_date} al {end_date})"
            except ValueError as err:
                show_snack(page, str(err), is_error=True)
                return

        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM transactions WHERE type='Income' AND date >= ? AND date <= ?", (start_date, end_date))
            transactions = [dict(row) for row in cursor.fetchall()]

            cursor.execute(
                """
                SELECT r.total_cost, r.start_date, r.end_date, v.plate, v.brand, v.model, c.first_name, c.last_name
                FROM repairs r
                JOIN vehicles v ON r.vehicle_id = v.id
                JOIN clients c ON v.client_id = c.id
                WHERE r.status = 'Completada'
                AND (r.end_date >= ? AND r.end_date <= ?)
                """,
                (start_date, end_date),
            )
            repair_income = [dict(row) for row in cursor.fetchall()]

            cursor.execute("SELECT * FROM expenses WHERE date >= ? AND date <= ?", (start_date, end_date))
            expenses = [dict(row) for row in cursor.fetchall()]
            conn.close()

            pdf_path = generate_financial_report(start_date, end_date, repair_income, transactions, expenses, period_name)
            page.close(report_dialog)
            show_snack(
                page,
                "Reporte generado exitosamente",
                action="Abrir PDF",
                on_action=lambda ev: open_file_os(pdf_path),
            )
        except Exception as ex:
            show_snack(page, f"Error al generar reporte: {ex}", is_error=True)

    report_year_field.on_submit = generate_report
    report_week_date.on_submit = generate_report

    report_dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Generar Reporte Financiero"),
        content=ft.Column([report_type_dropdown, report_month_dropdown, report_year_field, report_week_date], tight=True, width=360),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(report_dialog)),
            ft.ElevatedButton("Generar", on_click=generate_report),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    load_data()

    return ft.Container(
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Finanzas", size=30, weight=ft.FontWeight.BOLD),
                        ft.Row([
                            ft.ElevatedButton("Nuevo Ingreso Extra", icon="add", on_click=open_income_dialog, bgcolor="green", color="white"),
                            ft.ElevatedButton("Nuevo Gasto", icon="remove", on_click=open_expense_dialog, bgcolor="red", color="white"),
                            ft.ElevatedButton("Generar Reporte", icon="picture_as_pdf", on_click=lambda e: page.open(report_dialog), bgcolor="secondary", color="white"),
                            ft.IconButton("folder_open", tooltip="Abrir carpeta de reportes", on_click=lambda e: open_file_os(REPORTS_DIR)),
                        ], wrap=True),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Divider(),
                ft.Row(
                    [
                        ft.Container(content=ft.Column([ft.Text("Ingresos por Facturas", size=12, color="grey300"), invoices_income_text]), bgcolor="surfacevariant", padding=15, border_radius=10, expand=True),
                        ft.Container(content=ft.Column([ft.Text("Ingresos Extras", size=12, color="grey300"), extra_income_text]), bgcolor="surfacevariant", padding=15, border_radius=10, expand=True),
                        ft.Container(content=ft.Column([ft.Text("Gastos Totales", size=12, color="grey300"), expense_text]), bgcolor="surfacevariant", padding=15, border_radius=10, expand=True),
                        ft.Container(content=ft.Column([ft.Text("Balance Neto", size=12, color="grey300"), balance_text]), bgcolor="surfacevariant", padding=15, border_radius=10, expand=True),
                    ],
                    spacing=15,
                ),
                ft.Container(height=15),
                ft.Text("Historial de Ingresos", size=20, weight=ft.FontWeight.BOLD),
                ft.Container(
                    content=ft.Column([income_table], scroll=ft.ScrollMode.AUTO),
                    padding=10,
                    border=ft.border.all(1, "outline"),
                    border_radius=10,
                    height=220,
                ),
                ft.Container(height=15),
                ft.Text("Gastos", size=20, weight=ft.FontWeight.BOLD),
                ft.Container(
                    content=expenses_table,
                    padding=10,
                    border=ft.border.all(1, "outline"),
                    border_radius=10,
                    expand=True,
                ),
            ],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        ),
    )
