import os
import time
from datetime import datetime, timedelta
import flet as ft
from database import BASE_DIR, VEHICLE_PHOTOS_DIR, format_db_error, get_db_connection
from utils.camera_bridge import get_camera_manager
from utils.ui_helpers import confirm_delete_dialog, parse_number, safe_focus, show_snack


def _resolve_photo_path(path: str | None) -> str | None:
    if not path:
        return None
    if os.path.exists(path):
        return path
    candidate = os.path.join(BASE_DIR, path)
    if os.path.exists(candidate):
        return candidate
    return None


def VehiclesView(page: ft.Page):
    camera_manager = get_camera_manager(VEHICLE_PHOTOS_DIR)

    search_field = ft.TextField(
        label="Buscar por placa, marca, modelo o cliente",
        suffix_icon="search",
        width=400,
    )

    vehicles_table = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Marca")),
            ft.DataColumn(ft.Text("Modelo")),
            ft.DataColumn(ft.Text("Año")),
            ft.DataColumn(ft.Text("Placa")),
            ft.DataColumn(ft.Text("Cliente")),
            ft.DataColumn(ft.Text("Foto")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
    )

    def load_vehicles(search_query=None):
        conn = get_db_connection()
        cursor = conn.cursor()

        query = """
            SELECT v.*, c.first_name, c.last_name, c.phone
            FROM vehicles v
            JOIN clients c ON v.client_id = c.id
        """

        if search_query and search_query.strip():
            q = f"%{search_query.strip()}%"
            query += " WHERE v.plate LIKE ? OR v.brand LIKE ? OR v.model LIKE ? OR c.phone LIKE ? OR c.first_name LIKE ? OR c.last_name LIKE ?"
            query += " ORDER BY v.id DESC"
            cursor.execute(query, (q, q, q, q, q, q))
        else:
            query += " ORDER BY v.id DESC"
            cursor.execute(query)

        rows = cursor.fetchall()
        conn.close()

        vehicles_table.rows.clear()
        for row in rows:
            resolved_photo = _resolve_photo_path(row["photo_path"]) if "photo_path" in row.keys() else None
            if resolved_photo:
                photo_control = ft.IconButton(
                    "photo",
                    icon_color="blue",
                    tooltip="Ver Foto",
                    on_click=lambda e, path=resolved_photo: show_photo_dialog(path),
                )
            else:
                photo_control = ft.Icon("photo_camera", color="grey")

            vehicles_table.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row["id"]))),
                        ft.DataCell(ft.Text(row["brand"])),
                        ft.DataCell(ft.Text(row["model"])),
                        ft.DataCell(ft.Text(str(row["year"]))),
                        ft.DataCell(ft.Text(row["plate"])),
                        ft.DataCell(ft.Text(f"{row['first_name']} {row['last_name']}")),
                        ft.DataCell(photo_control),
                        ft.DataCell(
                            ft.Row([
                                ft.IconButton(
                                    "history",
                                    icon_color="orange",
                                    tooltip="Historial",
                                    on_click=lambda e, id=row["id"]: show_history_dialog(id),
                                ),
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
                                    on_click=lambda e, r=row: request_delete_vehicle(r),
                                ),
                            ])
                        ),
                    ]
                )
            )
        page.update()

    def show_photo_dialog(path):
        resolved = _resolve_photo_path(path)
        if not resolved:
            show_snack(page, "El archivo de imagen no se encuentra en disco.", is_error=True)
            return
        photo_dlg = ft.AlertDialog(
            title=ft.Text("Evidencia Fotográfica"),
            content=ft.Image(src=resolved, width=420, height=420, fit=ft.ImageFit.CONTAIN),
            actions=[ft.TextButton("Cerrar", on_click=lambda e: page.close(photo_dlg))],
        )
        page.open(photo_dlg)

    def show_history_dialog(vehicle_id):
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM vehicle_history WHERE vehicle_id = ? ORDER BY created_at DESC", (vehicle_id,))
        history_rows = cursor.fetchall()
        conn.close()

        history_list = ft.ListView(expand=True, spacing=10, padding=20)

        if not history_rows:
            history_list.controls.append(ft.Text("No hay historial registrado para este vehículo."))

        for row in history_rows:
            img_control = ft.Container()
            resolved_hist_photo = _resolve_photo_path(row["photo_path"])
            if resolved_hist_photo:
                img_control = ft.Image(src=resolved_hist_photo, width=200, height=200, fit=ft.ImageFit.CONTAIN, border_radius=10)

            try:
                utc_time = datetime.strptime(row["created_at"], "%Y-%m-%d %H:%M:%S")
                mexico_time = utc_time - timedelta(hours=6)
                formatted_time = mexico_time.strftime("%d/%m/%Y %I:%M %p")
            except (ValueError, TypeError):
                formatted_time = str(row["created_at"] or "")

            history_list.controls.append(
                ft.Container(
                    padding=10,
                    bgcolor="surfacevariant",
                    border_radius=10,
                    content=ft.Column([
                        ft.Text(f"Fecha: {formatted_time}", weight=ft.FontWeight.BOLD),
                        ft.Text(f"Detalles: {row['description'] or 'Sin detalles'}"),
                        img_control,
                    ]),
                )
            )

        history_dlg = ft.AlertDialog(
            title=ft.Text("Historial de Detalles"),
            content=ft.Container(width=500, height=600, content=history_list),
            actions=[ft.TextButton("Cerrar", on_click=lambda e: page.close(history_dlg))],
        )
        page.open(history_dlg)

    def request_delete_vehicle(row):
        def do_delete():
            conn = get_db_connection()
            cursor = conn.cursor()
            try:
                cursor.execute("DELETE FROM vehicle_history WHERE vehicle_id = ?", (row["id"],))
                cursor.execute("DELETE FROM vehicles WHERE id = ?", (row["id"],))
                conn.commit()
                load_vehicles(search_field.value)
                show_snack(page, "Vehículo eliminado")
            except Exception as ex:
                conn.rollback()
                show_snack(page, format_db_error(ex), is_error=True)
            finally:
                conn.close()

        confirm_delete_dialog(
            page,
            "Eliminar Vehículo",
            f"¿Seguro que deseas eliminar el vehículo {row['brand']} {row['model']} ({row['plate']})?",
            do_delete,
        )

    brand = ft.TextField(label="Marca")
    model = ft.TextField(label="Modelo")
    year = ft.TextField(label="Año", input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9]"))
    plate = ft.TextField(label="Placa")
    details = ft.TextField(label="Detalles (Golpes, rayones, etc.)", multiline=True)
    client_dropdown = ft.Dropdown(label="Cliente Propietario")

    img_qr = ft.Image(width=150, height=150, visible=False)
    txt_instrucciones = ft.Text("Presiona 'Vincular Cámara' para añadir foto...", color="grey400", size=12)
    img_resultado = ft.Image(width=200, height=200, fit=ft.ImageFit.CONTAIN, visible=False)
    current_photo_path = None
    current_vehicle_id = None

    def on_photo_received(path):
        nonlocal current_photo_path
        current_photo_path = path

        img_qr.visible = False
        txt_instrucciones.value = "¡Foto capturada exitosamente!"
        txt_instrucciones.color = "green400"

        img_resultado.src = path
        img_resultado.visible = True
        try:
            page.update()
        except Exception:
            pass

    def btn_vincular_click(e):
        plate_val = (plate.value or "").strip().upper()
        if not plate_val:
            show_snack(page, "Primero ingresa la placa para nombrar la foto.", is_error=True)
            return

        filename = f"{plate_val}_{int(time.time())}_evidencia.jpg"
        try:
            ruta_qr, url = camera_manager.iniciar_servicio(
                nombre_archivo_destino=filename,
                callback=on_photo_received,
            )
        except Exception as ex:
            show_snack(page, f"No se pudo iniciar la cámara móvil: {ex}", is_error=True)
            return

        img_qr.src = ruta_qr
        img_qr.visible = True
        txt_instrucciones.value = f"Escanea el QR con tu celular (misma red Wi-Fi).\nO entra a: {url}"
        txt_instrucciones.color = "amber300"
        img_resultado.visible = False
        page.update()

    btn_camera = ft.ElevatedButton(
        "Vincular Cámara",
        icon="camera_alt",
        on_click=btn_vincular_click,
        bgcolor="bluegrey100",
        color="black",
    )

    def load_clients_for_dropdown():
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, first_name, last_name, phone FROM clients ORDER BY first_name, last_name")
        clients = cursor.fetchall()
        conn.close()

        client_dropdown.options = [
            ft.dropdown.Option(key=str(c["id"]), text=f"{c['first_name']} {c['last_name']} ({c['phone']})")
            for c in clients
        ]

    def save_vehicle(e=None):
        brand_val = (brand.value or "").strip()
        model_val = (model.value or "").strip()
        plate_val = (plate.value or "").strip().upper()
        details_val = (details.value or "").strip()

        if not client_dropdown.value or not brand_val or not model_val or not plate_val:
            show_snack(page, "Cliente, Marca, Modelo y Placa son obligatorios.", is_error=True)
            return

        max_year = datetime.now().year + 1
        try:
            year_val = parse_number(year.value, "Año", as_int=True, min_value=1900, allow_zero=True)
            if year_val > max_year:
                raise ValueError(f"El año no puede ser mayor que {max_year}.")
        except ValueError as err:
            show_snack(page, str(err), is_error=True)
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            if current_vehicle_id is None:
                cursor.execute(
                    "INSERT INTO vehicles (client_id, brand, model, year, plate, details, photo_path) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (int(client_dropdown.value), brand_val, model_val, year_val, plate_val, details_val, current_photo_path),
                )
                new_id = cursor.lastrowid
                cursor.execute(
                    "INSERT INTO vehicle_history (vehicle_id, description, photo_path) VALUES (?, ?, ?)",
                    (new_id, details_val, current_photo_path),
                )
                msg = "Vehículo registrado"
            else:
                cursor.execute(
                    "UPDATE vehicles SET client_id=?, brand=?, model=?, year=?, plate=?, details=?, photo_path=? WHERE id=?",
                    (int(client_dropdown.value), brand_val, model_val, year_val, plate_val, details_val, current_photo_path, current_vehicle_id),
                )
                cursor.execute(
                    "INSERT INTO vehicle_history (vehicle_id, description, photo_path) VALUES (?, ?, ?)",
                    (current_vehicle_id, details_val, current_photo_path),
                )
                msg = "Vehículo actualizado"
            conn.commit()
            page.close(dialog)
            load_vehicles(search_field.value)
            show_snack(page, msg)
        except Exception as ex:
            show_snack(page, format_db_error(ex), is_error=True)
        finally:
            conn.close()

    brand.on_submit = lambda e: safe_focus(model)
    model.on_submit = lambda e: safe_focus(year)
    year.on_submit = lambda e: safe_focus(plate)
    plate.on_submit = save_vehicle

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Registrar Vehículo"),
        content=ft.Container(
            width=500,
            content=ft.Column([
                client_dropdown,
                brand,
                model,
                year,
                plate,
                details,
                ft.Divider(),
                ft.Text("Evidencia Fotográfica", weight=ft.FontWeight.BOLD),
                btn_camera,
                txt_instrucciones,
                img_qr,
                img_resultado,
            ], scroll=ft.ScrollMode.AUTO, height=500),
        ),
        actions=[
            ft.TextButton("Cancelar", on_click=lambda e: page.close(dialog)),
            ft.ElevatedButton("Guardar", on_click=save_vehicle),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def open_edit_dialog(row):
        nonlocal current_photo_path, current_vehicle_id
        current_vehicle_id = row["id"]
        load_clients_for_dropdown()
        brand.value = row["brand"]
        model.value = row["model"]
        year.value = str(row["year"])
        plate.value = row["plate"]
        details.value = row["details"] or ""
        client_dropdown.value = str(row["client_id"])

        raw_photo = row["photo_path"] if "photo_path" in row.keys() else None
        resolved = _resolve_photo_path(raw_photo)
        current_photo_path = resolved or raw_photo
        if resolved:
            img_resultado.src = resolved
            img_resultado.visible = True
            txt_instrucciones.value = "Foto actual cargada."
            txt_instrucciones.color = "green400"
        else:
            img_resultado.visible = False
            txt_instrucciones.value = "Sin foto registrada."
            txt_instrucciones.color = "grey400"

        img_qr.visible = False
        dialog.title = ft.Text("Editar Vehículo")
        page.open(dialog)

    def open_add_dialog(e):
        nonlocal current_photo_path, current_vehicle_id
        current_vehicle_id = None
        load_clients_for_dropdown()
        if not client_dropdown.options:
            show_snack(page, "Primero registra al menos un cliente antes de agregar un automóvil.", is_error=True)
            return

        brand.value = ""
        model.value = ""
        year.value = ""
        plate.value = ""
        details.value = ""
        client_dropdown.value = None

        current_photo_path = None
        img_qr.visible = False
        img_resultado.visible = False
        txt_instrucciones.value = "Presiona 'Vincular Cámara' para añadir foto..."
        txt_instrucciones.color = "grey400"

        dialog.title = ft.Text("Registrar Vehículo")
        page.open(dialog)

    search_field.on_change = lambda e: load_vehicles(search_field.value)
    search_field.on_submit = lambda e: load_vehicles(search_field.value)

    load_vehicles()

    return ft.Container(
        padding=20,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de Automóviles", size=30, weight=ft.FontWeight.BOLD),
                        ft.ElevatedButton(
                            "Nuevo Automóvil",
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
                    content=vehicles_table,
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
