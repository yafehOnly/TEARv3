import os
from datetime import datetime
from fpdf import FPDF
from database import REPORTS_DIR, get_db_connection


def _pdf_safe(text, max_len: int | None = None) -> str:
    s = "" if text is None else str(text)
    if max_len and len(s) > max_len:
        s = s[: max_len - 3] + "..."
    return s.encode("latin-1", "replace").decode("latin-1")


class FinancialReportPDF(FPDF):
    def header(self):
        self.set_font("Arial", "B", 16)
        self.cell(0, 10, _pdf_safe("Taller Eléctrico Automotriz Reyes (TEAR)"), 0, 1, "C")
        self.set_font("Arial", "", 10)
        self.cell(0, 5, _pdf_safe("Dirección del Taller: Avenida Paseo Celeste No. 17, Col: San Diego, Tlapa de Comonfort"), 0, 1, "C")
        self.cell(0, 5, _pdf_safe("Tel: 757 118 9515"), 0, 1, "C")
        self.ln(5)
        self.set_font("Arial", "B", 12)
        self.cell(0, 10, _pdf_safe("Reporte Financiero Oficial"), 0, 1, "C")
        self.ln(8)

    def footer(self):
        self.set_y(-15)
        self.set_font("Arial", "I", 8)
        self.cell(0, 10, _pdf_safe(f"Página {self.page_no()}"), 0, 0, "C")


def generate_financial_report(start_date, end_date, repair_income_ignored, transactions_raw, expenses, period_name):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT i.issue_date as date, i.total_amount as amount, i.id,
               c.first_name, c.last_name, v.brand, v.model
        FROM invoices i
        JOIN repairs r ON i.repair_id = r.id
        JOIN vehicles v ON r.vehicle_id = v.id
        JOIN clients c ON v.client_id = c.id
        WHERE i.issue_date >= ? AND i.issue_date <= ?
        ORDER BY i.issue_date ASC
        """,
        (start_date, end_date),
    )
    invoices_data = [dict(row) for row in cursor.fetchall()]
    conn.close()

    other_income_transactions = [t for t in transactions_raw if not t.get("related_repair_id")]

    pdf = FinancialReportPDF()
    pdf.add_page()

    # Period Info
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 8, _pdf_safe(f"Periodo: {period_name}"), 0, 1, "L")
    pdf.set_font("Arial", "", 11)
    pdf.cell(0, 8, _pdf_safe(f"Desde: {start_date}  Hasta: {end_date}"), 0, 1, "L")
    pdf.ln(5)

    total_invoices_income = sum(float(i["amount"]) for i in invoices_data)
    total_other_income = sum(float(t["amount"]) for t in other_income_transactions)
    total_expenses = sum(float(e["amount"]) for e in expenses)

    total_income = total_invoices_income + total_other_income
    net_balance = total_income - total_expenses

    # Executive Summary
    pdf.set_font("Arial", "B", 12)
    pdf.set_fill_color(200, 220, 255)
    pdf.cell(0, 10, _pdf_safe("Resumen Ejecutivo"), 1, 1, "L", fill=True)

    def summary_row(label, amount, is_bold=False, color=None):
        pdf.set_font("Arial", "B" if is_bold else "", 11)
        if color:
            pdf.set_text_color(*color)
        else:
            pdf.set_text_color(0, 0, 0)
        pdf.cell(140, 8, _pdf_safe(label), 1)
        pdf.cell(50, 8, f"${amount:,.2f}", 1, 1, "R")
        pdf.set_text_color(0, 0, 0)

    summary_row("Ingresos por Reparaciones (Facturas)", total_invoices_income)
    summary_row("Otros Ingresos", total_other_income)
    summary_row("Gastos Totales", total_expenses)
    balance_color = (0, 128, 0) if net_balance >= 0 else (255, 0, 0)
    summary_row("Balance Neto", net_balance, is_bold=True, color=balance_color)

    pdf.ln(10)

    # 1. Invoices Detail
    pdf.set_font("Arial", "B", 12)
    pdf.set_fill_color(230, 230, 230)
    pdf.cell(0, 10, _pdf_safe("Detalle de Ingresos por Reparaciones (Facturas)"), 1, 1, "L", fill=True)

    if invoices_data:
        pdf.set_font("Arial", "B", 10)
        pdf.cell(30, 8, _pdf_safe("Fecha"), 1)
        pdf.cell(60, 8, _pdf_safe("Vehículo"), 1)
        pdf.cell(60, 8, _pdf_safe("Cliente"), 1)
        pdf.cell(40, 8, _pdf_safe("Monto"), 1, 1, "R")

        pdf.set_font("Arial", "", 9)
        for i in invoices_data:
            pdf.cell(30, 8, _pdf_safe(i["date"]), 1)
            pdf.cell(60, 8, _pdf_safe(f"{i['brand']} {i['model']}", 30), 1)
            pdf.cell(60, 8, _pdf_safe(f"{i['first_name']} {i['last_name']}", 30), 1)
            pdf.cell(40, 8, f"${i['amount']:,.2f}", 1, 1, "R")
    else:
        pdf.set_font("Arial", "I", 10)
        pdf.cell(0, 10, _pdf_safe("No hay facturas registradas en este periodo."), 1, 1, "C")

    pdf.ln(10)

    # 2. Other Income Detail
    pdf.set_font("Arial", "B", 12)
    pdf.set_fill_color(230, 230, 230)
    pdf.cell(0, 10, _pdf_safe("Otros Ingresos"), 1, 1, "L", fill=True)

    if other_income_transactions:
        pdf.set_font("Arial", "B", 10)
        pdf.cell(30, 8, _pdf_safe("Fecha"), 1)
        pdf.cell(120, 8, _pdf_safe("Descripción"), 1)
        pdf.cell(40, 8, _pdf_safe("Monto"), 1, 1, "R")

        pdf.set_font("Arial", "", 9)
        for t in other_income_transactions:
            pdf.cell(30, 8, _pdf_safe(t["date"]), 1)
            pdf.cell(120, 8, _pdf_safe(t["description"], 68), 1)
            pdf.cell(40, 8, f"${t['amount']:,.2f}", 1, 1, "R")
    else:
        pdf.set_font("Arial", "I", 10)
        pdf.cell(0, 10, _pdf_safe("No hay otros ingresos registrados en este periodo."), 1, 1, "C")

    pdf.ln(10)

    # 3. Expenses Detail
    pdf.set_font("Arial", "B", 12)
    pdf.set_fill_color(230, 230, 230)
    pdf.cell(0, 10, _pdf_safe("Gastos"), 1, 1, "L", fill=True)

    if expenses:
        pdf.set_font("Arial", "B", 10)
        pdf.cell(30, 8, _pdf_safe("Fecha"), 1)
        pdf.cell(30, 8, _pdf_safe("Periodo"), 1)
        pdf.cell(90, 8, _pdf_safe("Descripción"), 1)
        pdf.cell(40, 8, _pdf_safe("Monto"), 1, 1, "R")

        pdf.set_font("Arial", "", 9)
        for e in expenses:
            pdf.cell(30, 8, _pdf_safe(e["date"]), 1)
            pdf.cell(30, 8, _pdf_safe(e["period_type"]), 1)
            pdf.cell(90, 8, _pdf_safe(e["description"], 50), 1)
            pdf.cell(40, 8, f"${e['amount']:,.2f}", 1, 1, "R")
    else:
        pdf.set_font("Arial", "I", 10)
        pdf.cell(0, 10, _pdf_safe("No hay gastos registrados en este periodo."), 1, 1, "C")

    os.makedirs(REPORTS_DIR, exist_ok=True)
    filename = os.path.join(REPORTS_DIR, f"reporte_financiero_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")
    pdf.output(filename)
    return filename
