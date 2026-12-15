from datetime import datetime, timedelta
from database import get_db_connection, hash_password, init_db


def seed_demo_data():
    init_db()
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Technicians + linked Users (keep existing Daniel Simon and add more)
    demo_technicians = [
        ("Daniel", "Simon", "7571266714", "daniel", "tecnico123"),
        ("Carlos", "Mendoza", "7571042211", "carlos", "tecnico123"),
        ("Luis", "Hernández", "7571083344", "luis", "tecnico123"),
        ("Roberto", "Ramírez", "7571124455", "roberto", "tecnico123"),
    ]

    for first_name, last_name, phone, username, raw_password in demo_technicians:
        full_name = f"{first_name} {last_name}"
        cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
        user_row = cursor.fetchone()
        if user_row:
            user_id = user_row["id"]
        else:
            cursor.execute(
                "INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, 'technician', ?)",
                (username, hash_password(raw_password), full_name),
            )
            user_id = cursor.lastrowid

        cursor.execute("SELECT id FROM technicians WHERE user_id = ?", (user_id,))
        if not cursor.fetchone():
            cursor.execute(
                "SELECT id FROM technicians WHERE first_name = ? AND last_name = ? AND user_id IS NULL",
                (first_name, last_name),
            )
            existing_tech = cursor.fetchone()
            if existing_tech:
                cursor.execute("UPDATE technicians SET user_id = ? WHERE id = ?", (user_id, existing_tech["id"]))
            else:
                cursor.execute(
                    "INSERT INTO technicians (first_name, last_name, phone, user_id) VALUES (?, ?, ?, ?)",
                    (first_name, last_name, phone, user_id),
                )

    # 2. Clients
    demo_clients = [
        ("María", "González", "7571011122", "Calle Hidalgo #45, Col. Centro"),
        ("José", "Martínez", "7571022233", "Av. Revolución #118, Col. San Francisco"),
        ("Laura", "Sánchez", "7571033344", "Calle Morelos #22, Col. Tepeyac"),
        ("Fernando", "López", "7571044455", "Blvd. Tlapa #89, Col. Aviación"),
        ("Patricia", "Torres", "7571055566", "Calle Guerrero #14, Col. Caltitlán"),
        ("Ricardo", "Flores", "7571066677", "Av. Juárez #210, Col. Centro"),
        ("Sofía", "Morales", "7571077788", "Calle Vicente Guerrero #7, Col. San Diego"),
        ("Alejandro", "Vargas", "7571088899", "Calle Zaragoza #53, Col. Santa Anita"),
    ]
    for first_name, last_name, phone, address in demo_clients:
        cursor.execute("SELECT id FROM clients WHERE phone = ?", (phone,))
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO clients (first_name, last_name, phone, address) VALUES (?, ?, ?, ?)",
                (first_name, last_name, phone, address),
            )

    # 3. Vehicles (link to clients by phone)
    demo_vehicles = [
        ("7571011122", "Volkswagen", "Jetta", 2018, "GRO-101-A", "Testigo de batería encendido intermitente"),
        ("7571022233", "Toyota", "Hilux", 2021, "GRO-204-B", "Falla en marcha al encender en frío"),
        ("7571033344", "Honda", "Civic", 2017, "GRO-309-C", "Revisión de faros LED y fusibles"),
        ("7571044455", "Ford", "Ranger", 2020, "GRO-412-D", "Descarga rápida de batería durante la noche"),
        ("7571055566", "Nissan", "NP300", 2022, "GRO-515-E", "Check Engine encendido, pérdida de potencia"),
        ("7571066677", "Mazda", "Mazda 3", 2019, "GRO-618-F", "Aire acondicionado no enfría"),
        ("7571077788", "Chevrolet", "Aveo", 2016, "GRO-721-G", "Ventana eléctrica izquierda atascada"),
        ("7571088899", "Kia", "Rio", 2023, "GRO-824-H", "Mantenimiento preventivo y escaneo"),
        ("7571155862", "Hyundai", "Accent", 2020, "GRO-927-J", "Revisión general sistema de carga"),
        ("7571022233", "Nissan", "Sentra", 2015, "GRO-030-K", "Falla en sensor de oxígeno"),
    ]
    for phone, brand, model, year, plate, details in demo_vehicles:
        cursor.execute("SELECT id FROM vehicles WHERE plate = ?", (plate,))
        if not cursor.fetchone():
            client_row = cursor.execute("SELECT id FROM clients WHERE phone = ?", (phone,)).fetchone()
            if client_row:
                cursor.execute(
                    "INSERT INTO vehicles (client_id, brand, model, year, plate, details) VALUES (?, ?, ?, ?, ?, ?)",
                    (client_row["id"], brand, model, year, plate, details),
                )
                vehicle_id = cursor.lastrowid
                cursor.execute(
                    "INSERT INTO vehicle_history (vehicle_id, description, photo_path) VALUES (?, ?, ?)",
                    (vehicle_id, details, None),
                )

    # 4. Services
    demo_services = [
        ("Diagnóstico con Escáner OBD-II", "Escaneo computarizado de códigos de falla y sensores", 350.0),
        ("Reparación de Alternador", "Desmontaje, cambio de carbones/regulador y prueba en banco", 850.0),
        ("Reparación de Marcha", "Servicio completo de motor de arranque y solenoide", 750.0),
        ("Cambio e Instalación de Batería", "Reemplazo, limpieza de terminales y prueba de carga", 250.0),
        ("Detección de Corto Circuito", "Localización y reparación de fuga de corriente o corto en arnés", 600.0),
        ("Afinación Eléctrica e Inyectores", "Limpieza ultrasónica de inyectores y cuerpo de aceleración", 900.0),
        ("Mantenimiento de Luces y Faros", "Cambio de focos, balastras y ajuste de faros", 300.0),
        ("Servicio de Aire Acondicionado", "Revisión de compresor, relevadores y carga de gas R134a", 950.0),
        ("Reparación de Elevador Eléctrico", "Revisión de motor y switch de ventana eléctrica", 450.0),
    ]
    for name, desc, price in demo_services:
        cursor.execute("SELECT id FROM services WHERE name = ?", (name,))
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO services (name, description, price) VALUES (?, ?, ?)",
                (name, desc, price),
            )

    # 5. Parts (Refacciones)
    demo_parts = [
        ("Batería LTH 12V 600CCA", 8, 2450.0),
        ("Alternador Remanufacturado 90A", 3, 2800.0),
        ("Regulador de Voltaje Bosch", 6, 480.0),
        ("Juego de Carbones para Marcha", 15, 160.0),
        ("Solenoide de Arranque Universal", 4, 420.0),
        ("Bujía Iridium NGK", 24, 195.0),
        ("Bobina de Encendido", 7, 780.0),
        ("Sensor de Oxígeno (O2)", 3, 1150.0),
        ("Relevador 12V 40A 5 Pines", 20, 85.0),
        ("Kit de Fusibles Mini/Estándar", 18, 120.0),
        ("Foco LED H4 Alta Luminosidad (Par)", 5, 650.0),
        ("Banda de Alternador 6PK", 9, 320.0),
    ]
    for name, stock, base_price in demo_parts:
        cursor.execute("SELECT id FROM parts WHERE name = ?", (name,))
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO parts (name, stock, base_price) VALUES (?, ?, ?)",
                (name, stock, base_price),
            )

    # 6. Tools
    demo_tools = [
        ("Escáner Automotriz Launch OBD-II", "Equipo de diagnóstico multimarca", 2),
        ("Multímetro Digital Fluke", "Medición de voltaje, resistencia y amperaje", 3),
        ("Probador de Baterías y Alternador", "Analizador digital de carga 12V", 2),
        ("Cautín y Estación de Soldadura", "Para reparación de arneses y tarjetas", 2),
        ("Juego de Dados y Matracas 1/2\"", "Estuche métrico/estándar 40 piezas", 3),
    ]
    for name, desc, qty in demo_tools:
        cursor.execute("SELECT id FROM tools WHERE name = ?", (name,))
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO tools (name, description, quantity) VALUES (?, ?, ?)",
                (name, desc, qty),
            )

    # 7. Sample Repairs (some 'En Proceso' and some 'Completada' ready to invoice)
    today = datetime.now().strftime("%Y-%m-%d")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    sample_repairs = [
        (
            "GRO-101-A",
            "daniel",
            "Completada",
            "Cambio de regulador de voltaje y prueba de alternador",
            yesterday,
            today,
            ["Reparación de Alternador"],
            [("Regulador de Voltaje Bosch", 1)],
        ),
        (
            "GRO-204-B",
            "carlos",
            "Completada",
            "Servicio de marcha y reemplazo de solenoide",
            yesterday,
            today,
            ["Reparación de Marcha"],
            [("Solenoide de Arranque Universal", 1)],
        ),
        (
            "GRO-412-D",
            "daniel",
            "En Proceso",
            "Detección de fuga de corriente y cambio de batería",
            today,
            None,
            ["Detección de Corto Circuito", "Cambio e Instalación de Batería"],
            [("Batería LTH 12V 600CCA", 1)],
        ),
        (
            "GRO-515-E",
            "luis",
            "En Proceso",
            "Diagnóstico OBD-II por testigo Check Engine",
            today,
            None,
            ["Diagnóstico con Escáner OBD-II"],
            [],
        ),
    ]

    for plate, tech_username, status, details, start_date, end_date, svc_names, part_items in sample_repairs:
        vehicle = cursor.execute("SELECT id FROM vehicles WHERE plate = ?", (plate,)).fetchone()
        tech = cursor.execute(
            "SELECT t.id FROM technicians t JOIN users u ON t.user_id = u.id WHERE u.username = ?",
            (tech_username,),
        ).fetchone()
        if not vehicle or not tech:
            continue

        existing = cursor.execute(
            "SELECT id FROM repairs WHERE vehicle_id = ? AND general_details = ?",
            (vehicle["id"], details),
        ).fetchone()
        if existing:
            continue

        total_cost = 0.0
        svc_rows = []
        for s_name in svc_names:
            s = cursor.execute("SELECT id, price FROM services WHERE name = ?", (s_name,)).fetchone()
            if s:
                svc_rows.append(s)
                total_cost += float(s["price"])

        part_rows = []
        for p_name, qty in part_items:
            p = cursor.execute("SELECT id, base_price FROM parts WHERE name = ?", (p_name,)).fetchone()
            if p:
                part_rows.append((p["id"], qty, float(p["base_price"])))
                total_cost += float(p["base_price"]) * qty

        cursor.execute(
            """
            INSERT INTO repairs (vehicle_id, technician_id, status, general_details, start_date, end_date, total_cost)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (vehicle["id"], tech["id"], status, details, start_date, end_date, total_cost),
        )
        repair_id = cursor.lastrowid

        for s in svc_rows:
            cursor.execute(
                "INSERT INTO repair_services (repair_id, service_id, price_at_moment) VALUES (?, ?, ?)",
                (repair_id, s["id"], s["price"]),
            )
        for p_id, qty, p_price in part_rows:
            cursor.execute(
                "INSERT INTO repair_parts (repair_id, part_id, quantity, price_at_moment) VALUES (?, ?, ?, ?)",
                (repair_id, p_id, qty, p_price),
            )

    conn.commit()
    conn.close()
    print("Demo data seeded successfully.")


if __name__ == "__main__":
    seed_demo_data()
