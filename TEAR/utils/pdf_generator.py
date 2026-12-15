import os
from datetime import datetime
from fpdf import FPDF
from database import INVOICES_DIR


def _pdf_safe(text, max_len: int | None = None) -> str:
    s = "" if text is None else str(text)
    if max_len and len(s) > max_len:
        s = s[: max_len - 3] + "..."
    return s.encode("latin-1", "replace").decode("latin-1")


class PDFInvoice(FPDF):
    def header(self):
        self.set_font("Arial", "B", 15)
        self.cell(0, 10, _pdf_safe("Taller Eléctrico Automotriz Reyes (TEAR)"), 0, 1, "C")
        self.set_font("Arial", "", 10)
        self.cell(0, 5, _pdf_safe("Dirección del Taller: Avenida Paseo Celeste No. 17, Col: San Diego, Tlapa de Comonfort"), 0, 1, "C")
        self.cell(0, 5, _pdf_safe("Tel: 757 118 9515"), 0, 1, "C")
        self.ln(10)

    def footer(self):
        self.set_y(-15)
        self.set_font("Arial", "I", 8)
        self.cell(0, 10, _pdf_safe(f"Página {self.page_no()}"), 0, 0, "C")


def generate_invoice_pdf(
    repair_data,
    services,
    parts,
    expenses,
    invoice_number,
    issue_date: str | None = None,
    attended_by: str | None = None,
):
    pdf = PDFInvoice()
    pdf.add_page()

    date_display = issue_date or datetime.now().strftime("%d/%m/%Y")

    # Invoice Info
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, _pdf_safe(f"FACTURA #{invoice_number}"), 0, 1, "R")
    pdf.set_font("Arial", "", 10)
    pdf.cell(0, 5, _pdf_safe(f"Fecha: {date_display}"), 0, 1, "R")
    if attended_by:
        pdf.set_font("Arial", "B", 10)
        pdf.cell(0, 6, _pdf_safe(f"Te atendió: {attended_by}"), 0, 1, "R")
    pdf.ln(8)

    # Client & Vehicle Info
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, _pdf_safe("Información del Cliente y Vehículo"), 0, 1)
    pdf.set_font("Arial", "", 10)
    pdf.cell(0, 5, _pdf_safe(f"Cliente: {repair_data['first_name']} {repair_data['last_name']}"), 0, 1)
    pdf.cell(0, 5, _pdf_safe(f"Vehículo: {repair_data['brand']} {repair_data['model']} ({repair_data['year']})"), 0, 1)
    pdf.cell(0, 5, _pdf_safe(f"Placa: {repair_data['plate']}"), 0, 1)
    pdf.ln(8)

    # Services Table
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, _pdf_safe("Servicios Realizados"), 0, 1)
    pdf.set_font("Arial", "B", 10)
    pdf.cell(140, 7, _pdf_safe("Descripción"), 1)
    pdf.cell(50, 7, _pdf_safe("Precio"), 1, 1, "R")

    pdf.set_font("Arial", "", 10)
    total_services = 0.0
    if services:
        for s in services:
            pdf.cell(140, 7, _pdf_safe(s["name"], 65), 1)
            pdf.cell(50, 7, f"${s['price_at_moment']:,.2f}", 1, 1, "R")
            total_services += float(s["price_at_moment"])
    else:
        pdf.set_font("Arial", "I", 9)
        pdf.cell(190, 7, _pdf_safe("Sin servicios registrados"), 1, 1, "C")

    pdf.ln(5)

    # Parts Table
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, _pdf_safe("Refacciones Utilizadas"), 0, 1)
    pdf.set_font("Arial", "B", 10)
    pdf.cell(100, 7, _pdf_safe("Descripción"), 1)
    pdf.cell(20, 7, _pdf_safe("Cant."), 1, 0, "C")
    pdf.cell(30, 7, _pdf_safe("P. Unit"), 1, 0, "R")
    pdf.cell(40, 7, _pdf_safe("Total"), 1, 1, "R")

    pdf.set_font("Arial", "", 10)
    total_parts = 0.0
    if parts:
        for p in parts:
            subtotal = int(p["quantity"]) * float(p["price_at_moment"])
            pdf.cell(100, 7, _pdf_safe(p["name"], 45), 1)
            pdf.cell(20, 7, str(p["quantity"]), 1, 0, "C")
            pdf.cell(30, 7, f"${p['price_at_moment']:,.2f}", 1, 0, "R")
            pdf.cell(40, 7, f"${subtotal:,.2f}", 1, 1, "R")
            total_parts += subtotal
    else:
        pdf.set_font("Arial", "I", 9)
        pdf.cell(190, 7, _pdf_safe("Sin refacciones registradas"), 1, 1, "C")

    pdf.ln(6)

    # Expenses Table
    total_expenses = 0.0
    if expenses:
        pdf.set_font("Arial", "B", 12)
        pdf.cell(0, 10, _pdf_safe("Gastos Extra"), 0, 1)
        pdf.set_font("Arial", "B", 10)
        pdf.cell(140, 7, _pdf_safe("Descripción"), 1)
        pdf.cell(50, 7, _pdf_safe("Monto"), 1, 1, "R")

        pdf.set_font("Arial", "", 10)
        for ex in expenses:
            pdf.cell(140, 7, _pdf_safe(ex["description"], 65), 1)
            pdf.cell(50, 7, f"${ex['amount']:,.2f}", 1, 1, "R")
            total_expenses += float(ex["amount"])

        pdf.ln(6)

    # Totals
    grand_total = total_services + total_parts + total_expenses
    pdf.set_font("Arial", "B", 12)
    pdf.cell(140, 10, _pdf_safe("Total a Pagar:"), 0, 0, "R")
    pdf.cell(50, 10, f"${grand_total:,.2f}", 0, 1, "R")

    pdf.ln(15)
    pdf.set_font("Arial", "I", 10)
    pdf.cell(0, 8, _pdf_safe("¡Gracias por su preferencia!"), 0, 1, "C")
    if attended_by:
        pdf.set_font("Arial", "B", 10)
        pdf.cell(0, 6, _pdf_safe(f"Te atendió: {attended_by}"), 0, 1, "C")

    os.makedirs(INVOICES_DIR, exist_ok=True)
    filename = os.path.join(INVOICES_DIR, f"factura_{invoice_number}.pdf")
    pdf.output(filename)
    return filename
