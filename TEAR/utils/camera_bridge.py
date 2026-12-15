import glob
import hmac
import io
import logging
import os
import re
import secrets
import socket
import threading
import time
import qrcode
from flask import Flask, g, render_template_string, request
from PIL import Image, UnidentifiedImageError
from werkzeug.serving import WSGIRequestHandler, make_server
from database import VEHICLE_PHOTOS_DIR

# Desactivar logs molestos de Flask en la consola
log = logging.getLogger("werkzeug")
log.setLevel(logging.ERROR)

_camera_instance = None
_camera_lock = threading.Lock()
_ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


class _SecureRequestHandler(WSGIRequestHandler):
    """Custom WSGI handler that hides Werkzeug/Python version strings."""

    server_version = "TEAR-Cam"
    sys_version = ""

    def version_string(self):
        return "TEAR-Cam"


def get_camera_manager(directorio_guardado: str | None = None):
    """Return a shared singleton instance of GestorCamaraMovil."""
    global _camera_instance
    with _camera_lock:
        if _camera_instance is None:
            _camera_instance = GestorCamaraMovil(directorio_guardado or VEHICLE_PHOTOS_DIR)
        return _camera_instance


class GestorCamaraMovil:
    def __init__(self, directorio_guardado=VEHICLE_PHOTOS_DIR):
        self.app = Flask(__name__)
        self.app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024  # 15 MB max
        self.directorio = os.path.abspath(directorio_guardado)
        self.puerto = 5000
        self.callback_exito = None
        self.nombre_archivo_actual = "evidencia_temp.jpg"
        self._csrf_tokens: set[str] = set()
        self._csrf_lock = threading.Lock()

        os.makedirs(self.directorio, exist_ok=True)
        self._configurar_rutas()

        self.server = None
        self.server_thread = None
        self._start_lock = threading.Lock()

    def _issue_csrf_token(self) -> str:
        token = secrets.token_urlsafe(32)
        with self._csrf_lock:
            if len(self._csrf_tokens) > 200:
                self._csrf_tokens.clear()
            self._csrf_tokens.add(token)
        return token

    def _consume_csrf_token(self, submitted: str | None) -> bool:
        if not submitted:
            return False
        with self._csrf_lock:
            for existing in list(self._csrf_tokens):
                if hmac.compare_digest(existing, submitted):
                    self._csrf_tokens.discard(existing)
                    return True
        return False

    def _obtener_ip_local(self):
        """Detecta la IP de la máquina en la red local (Wifi/Ethernet/USB Tethering)."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 1))
            ip = s.getsockname()[0]
        except Exception:
            ip = "127.0.0.1"
        finally:
            s.close()
        return ip

    def _limpiar_qr_anteriores(self):
        for old_qr in glob.glob(os.path.join(self.directorio, "temp_qr_code*.png")):
            try:
                os.remove(old_qr)
            except OSError:
                pass

    def _sanitizar_nombre_archivo(self, nombre: str) -> str:
        base = os.path.basename(nombre)
        return re.sub(r"[^A-Za-z0-9._-]", "_", base) or "evidencia_temp.jpg"

    def _configurar_rutas(self):
        HTML_TEMPLATE = """<!doctype html>
<html lang="es">
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta charset="UTF-8">
    <title>Subir Evidencia - TEAR</title>
    <style nonce="{{ csp_nonce }}">
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            text-align: center;
            padding: 20px;
            background-color: #2b2b2b;
            color: #e0e0e0;
            margin: 0;
        }
        .brand-container { margin-bottom: 20px; padding-top: 20px; }
        .brand-icon { font-size: 40px; }
        .brand-title { color: #ffc107; font-size: 36px; font-weight: bold; margin: 0; letter-spacing: 2px; }
        .brand-subtitle { color: #a0a0a0; font-size: 14px; margin-top: 5px; }
        .step-hint { color: #aaaaaa; }
        input[type="file"] { display: none; }
        .custom-file-upload {
            display: inline-block;
            padding: 20px;
            width: 85%;
            cursor: pointer;
            background-color: #3e3e3e;
            border: 2px dashed #666;
            border-radius: 8px;
            color: #ffffff;
            font-size: 18px;
            margin-top: 20px;
            transition: background 0.3s;
        }
        .custom-file-upload.selected {
            border-color: #ffc107;
            background-color: #2b2b2b;
        }
        .custom-file-upload:hover {
            background-color: #4a4a4a;
            border-color: #ffc107;
        }
        .btn-submit {
            background-color: #ffc107;
            color: #1a1a1a;
            padding: 18px;
            border: none;
            border-radius: 8px;
            font-size: 18px;
            font-weight: bold;
            width: 95%;
            margin-top: 30px;
            cursor: pointer;
            box-shadow: 0 4px 6px rgba(0,0,0,0.3);
            display: none;
        }
        .btn-submit.visible { display: inline-block; }
        #file-name {
            margin-top: 15px;
            font-style: italic;
            color: #ffc107;
            height: 20px;
        }
    </style>
</head>
<body>
    <div class="brand-container">
        <div class="brand-icon">📷</div>
        <h1 class="brand-title">TEAR</h1>
        <div class="brand-subtitle">Taller Eléctrico Automotriz "Reyes"</div>
    </div>
    <h3>Nueva Evidencia</h3>
    <p class="step-hint">Paso 1: Captura la imagen</p>
    <form method="post" enctype="multipart/form-data">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <label for="file-upload" class="custom-file-upload">
            Tocar aquí para tomar foto
        </label>
        <input id="file-upload" type="file" name="file" accept="image/*" capture="environment">
        <div id="file-name"></div>
        <input id="submit-btn" class="btn-submit" type="submit" value="GUARDAR FOTO EN SISTEMA">
    </form>
    <script nonce="{{ csp_nonce }}">
        document.getElementById('file-upload').addEventListener('change', function () {
            var input = document.getElementById('file-upload');
            var fileNameDisplay = document.getElementById('file-name');
            var submitBtn = document.getElementById('submit-btn');
            var label = document.querySelector('.custom-file-upload');
            if (input.files && input.files.length > 0) {
                fileNameDisplay.textContent = "Foto capturada exitosamente";
                label.classList.add('selected');
                label.textContent = "¿Cambiar foto?";
                submitBtn.classList.add('visible');
            }
        });
    </script>
</body>
</html>
"""

        SUCCESS_TEMPLATE = """<!doctype html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Evidencia Guardada - TEAR</title>
    <style nonce="{{ csp_nonce }}">
        body { text-align: center; padding: 50px; font-family: sans-serif; background: #2b2b2b; color: #fff; margin: 0; }
        h1 { color: #4caf50; }
    </style>
</head>
<body>
    <h1>¡Listo!</h1>
    <p>La foto se ha guardado en el sistema.</p>
    <p>Ya puedes cerrar esta ventana.</p>
</body>
</html>
"""

        @self.app.before_request
        def _prepare_nonce():
            g.csp_nonce = secrets.token_urlsafe(16)

        @self.app.after_request
        def _apply_security_headers(response):
            nonce = getattr(g, "csp_nonce", secrets.token_urlsafe(16))
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Cache-Control"] = "no-store"
            response.headers["Content-Security-Policy"] = (
                f"default-src 'self'; "
                f"script-src 'self' 'nonce-{nonce}'; "
                f"style-src 'self' 'nonce-{nonce}'; "
                f"img-src 'self' data:; "
                f"form-action 'self'; "
                f"frame-ancestors 'none'; "
                f"base-uri 'none'; "
                f"object-src 'none'"
            )
            return response

        @self.app.route("/", methods=["GET", "POST"])
        def index():
            if request.method == "POST":
                submitted_token = request.form.get("csrf_token")
                if not self._consume_csrf_token(submitted_token):
                    return "Token CSRF inválido o expirado", 403

                if "file" not in request.files:
                    return "No se encontró archivo", 400
                file = request.files["file"]
                if file.filename == "":
                    return "No seleccionaste archivo", 400

                ext = os.path.splitext(file.filename)[1].lower()
                if ext not in _ALLOWED_IMAGE_EXTS:
                    return "Formato de archivo no permitido (solo JPG, PNG o WEBP)", 400

                raw_bytes = file.read()
                try:
                    with Image.open(io.BytesIO(raw_bytes)) as img:
                        img.verify()
                except (UnidentifiedImageError, Exception):
                    return "El archivo subido no es una imagen válida", 400

                safe_name = self._sanitizar_nombre_archivo(self.nombre_archivo_actual)
                ruta_completa = os.path.join(self.directorio, safe_name)
                with open(ruta_completa, "wb") as out_fh:
                    out_fh.write(raw_bytes)

                if self.callback_exito:
                    self.callback_exito(ruta_completa)

                return render_template_string(SUCCESS_TEMPLATE, csp_nonce=g.csp_nonce)

            csrf_token = self._issue_csrf_token()
            return render_template_string(HTML_TEMPLATE, csrf_token=csrf_token, csp_nonce=g.csp_nonce)

    def _asegurar_servidor(self):
        with self._start_lock:
            if self.server_thread is not None and self.server_thread.is_alive():
                return

            last_err = None
            for port_candidate in range(5000, 5010):
                try:
                    self.server = make_server(
                        "0.0.0.0",
                        port_candidate,
                        self.app,
                        threaded=True,
                        request_handler=_SecureRequestHandler,
                    )
                    self.puerto = port_candidate
                    self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
                    self.server_thread.start()
                    return
                except OSError as ex:
                    last_err = ex
            raise RuntimeError(f"No se pudo iniciar el servidor de cámara (puertos 5000-5009 ocupados): {last_err}")

    def iniciar_servicio(self, nombre_archivo_destino, callback):
        os.makedirs(self.directorio, exist_ok=True)
        self.nombre_archivo_actual = self._sanitizar_nombre_archivo(nombre_archivo_destino)
        self.callback_exito = callback

        self._asegurar_servidor()

        ip = self._obtener_ip_local()
        url = f"http://{ip}:{self.puerto}"

        self._limpiar_qr_anteriores()
        qr = qrcode.make(url)
        timestamp_qr = int(time.time() * 1000)
        ruta_qr = os.path.join(self.directorio, f"temp_qr_code_{timestamp_qr}.png")
        qr.save(ruta_qr)

        return ruta_qr, url
