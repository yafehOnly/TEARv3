import os
import subprocess
import sys
from datetime import datetime
import flet as ft


def show_snack(page: ft.Page, message: str, is_error: bool = False, action: str | None = None, on_action=None):
    """Display a SnackBar using the Flet 0.28+ page.open API."""
    bgcolor = "red800" if is_error else None
    text_color = "white" if is_error else None
    snack = ft.SnackBar(
        content=ft.Text(message, color=text_color),
        bgcolor=bgcolor,
        action=action,
        on_action=on_action,
    )
    page.open(snack)


def safe_focus(control: ft.Control):
    """Focus a control safely without crashing if it is not yet mounted."""
    try:
        if getattr(control, "page", None) is not None:
            control.focus()
    except Exception:
        pass


def confirm_delete_dialog(page: ft.Page, title: str, message: str, on_confirm):
    """Show a reusable confirmation dialog before deleting records."""
    def handle_confirm(e):
        page.close(dlg)
        on_confirm()

    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text(title),
        content=ft.Text(message),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(dlg)),
            ft.ElevatedButton(
                "Eliminar",
                bgcolor="red",
                color="white",
                on_click=handle_confirm,
            ),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    page.open(dlg)


def parse_number(value: str | None, field_name: str, as_int: bool = False, min_value: float = 0.0, allow_zero: bool = False):
    """Validate and parse a numeric input, raising ValueError with a friendly Spanish message."""
    raw = (value or "").strip()
    if not raw:
        raise ValueError(f"El campo '{field_name}' es obligatorio.")
    try:
        parsed = int(raw) if as_int else float(raw)
    except ValueError:
        tipo = "número entero" if as_int else "número válido"
        raise ValueError(f"'{field_name}' debe ser un {tipo}.")

    if allow_zero:
        if parsed < min_value:
            raise ValueError(f"'{field_name}' no puede ser menor que {min_value}.")
    else:
        if parsed <= min_value:
            raise ValueError(f"'{field_name}' debe ser mayor que {min_value}.")
    return parsed


def validate_date_str(value: str | None, field_name: str = "Fecha") -> str:
    """Validate YYYY-MM-DD date string."""
    raw = (value or "").strip()
    try:
        datetime.strptime(raw, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"'{field_name}' debe tener formato YYYY-MM-DD válido.")
    return raw


def open_file_os(path: str) -> tuple[bool, str | None]:
    """Open a file using the default OS application safely."""
    if not path or not os.path.exists(path):
        return False, "El archivo no existe en el disco."
    abs_path = os.path.abspath(path)
    try:
        if os.name == "nt":
            os.startfile(abs_path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", abs_path])
        else:
            subprocess.Popen(["xdg-open", abs_path])
        return True, None
    except Exception as ex:
        return False, f"No se pudo abrir el archivo: {ex}"
