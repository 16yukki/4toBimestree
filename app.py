import os
import sqlite3
from datetime import datetime

from flask import Flask, jsonify, render_template, request

import config


# Ruta absoluta a la base de datos: funciona aunque se ejecute app.py desde otra carpeta.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "reservas.db")

app = Flask(__name__)


def obtener_conexion():
    """Abre una conexion SQLite con filas accesibles por nombre de columna."""
    conexion = sqlite3.connect(DATABASE)
    conexion.row_factory = sqlite3.Row
    # SQLite comprueba claves foraneas en cada conexion.
    conexion.execute("PRAGMA foreign_keys = ON")
    return conexion


def inicializar_base_datos():
    """Crea las tablas si no existen y carga datos iniciales de ejemplo."""
    conexion = obtener_conexion()
    try:
        conexion.executescript(
            """
            CREATE TABLE IF NOT EXISTS cancha (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                deporte TEXT NOT NULL,
                precio_hora REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reserva (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cancha_id INTEGER NOT NULL,
                cliente_nombre TEXT NOT NULL,
                cliente_telefono TEXT NOT NULL,
                fecha TEXT NOT NULL,
                hora INTEGER NOT NULL,
                estado TEXT NOT NULL DEFAULT 'Confirmada',
                FOREIGN KEY (cancha_id) REFERENCES cancha(id)
            );
            """
        )

        # Solo se agregan las canchas predeterminadas si no existe ninguna.
        cantidad_canchas = conexion.execute("SELECT COUNT(*) FROM cancha").fetchone()[0]
        if cantidad_canchas == 0:
            conexion.execute(
                "INSERT INTO cancha (nombre, deporte, precio_hora) VALUES (?, ?, ?)",
                ("Cancha 1 - Futbol 5", "Fútbol", 25000),
            )
            conexion.execute(
                "INSERT INTO cancha (nombre, deporte, precio_hora) VALUES (?, ?, ?)",
                ("Cancha 2 - Basquet", "Básquet", 22000),
            )
            conexion.execute(
                "INSERT INTO cancha (nombre, deporte, precio_hora) VALUES (?, ?, ?)",
                ("Cancha 3 - Tenis", "Tenis", 18000),
            )

        # Las reservas iniciales permiten probar la interfaz sin configuracion adicional.
        cantidad_reservas = conexion.execute("SELECT COUNT(*) FROM reserva").fetchone()[0]
        if cantidad_reservas == 0:
            hoy = datetime.now().strftime("%Y-%m-%d")
            conexion.execute(
                """
                INSERT INTO reserva
                    (cancha_id, cliente_nombre, cliente_telefono, fecha, hora, estado)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (1, "Juan Perez", "595971123456", hoy, 18, "Confirmada"),
            )
            conexion.execute(
                """
                INSERT INTO reserva
                    (cancha_id, cliente_nombre, cliente_telefono, fecha, hora, estado)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (2, "Maria Gomez", "595981654321", hoy, 20, "Confirmada"),
            )

        conexion.commit()
    finally:
        conexion.close()


def respuesta_error(mensaje, codigo):
    """Construye una respuesta JSON uniforme para los errores de la API."""
    return jsonify({"error": mensaje}), codigo


def reservar_actualmente_bloqueado():
    """Devuelve True cuando el servidor fue configurado como solo lectura."""
    return bool(config.MODO_SOLO_LECTURA)


def validar_fecha(fecha):
    """Comprueba que el texto recibido sea una fecha real con formato YYYY-MM-DD."""
    if not isinstance(fecha, str):
        return False
    try:
        datetime.strptime(fecha, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def validar_hora(hora):
    """Valida tipo entero y rango horario configurado; rechaza texto como 18."""
    if isinstance(hora, bool) or not isinstance(hora, int):
        return False
    return config.HORARIO_APERTURA <= hora < config.HORARIO_CIERRE


@app.get("/")
def pagina_principal():
    """Sirve la interfaz web incluida en templates/index.html."""
    return render_template("index.html")


@app.get("/api/config")
def api_configuracion():
    """Expone los parametros configurables a la interfaz y a los clientes REST."""
    return jsonify(
        {
            "MODO_SOLO_LECTURA": config.MODO_SOLO_LECTURA,
            "MAX_RESERVAS_POR_DIA": config.MAX_RESERVAS_POR_DIA,
            "HORARIO_APERTURA": config.HORARIO_APERTURA,
            "HORARIO_CIERRE": config.HORARIO_CIERRE,
        }
    )


@app.get("/api/canchas")
def api_canchas():
    """Devuelve todas las canchas disponibles."""
    conexion = obtener_conexion()
    try:
        filas = conexion.execute(
            "SELECT id, nombre, deporte, precio_hora FROM cancha ORDER BY id"
        ).fetchall()
        return jsonify([dict(fila) for fila in filas])
    finally:
        conexion.close()


@app.get("/api/reservas")
def api_reservas():
    """Lista reservas con datos de cancha y permite filtrar por deporte y/o fecha."""
    deporte = request.args.get("deporte")
    fecha = request.args.get("fecha")
    condiciones = []
    parametros = []

    if deporte:
        condiciones.append("c.deporte = ?")
        parametros.append(deporte)
    if fecha:
        if not validar_fecha(fecha):
            return respuesta_error("El parametro fecha debe tener formato YYYY-MM-DD.", 400)
        condiciones.append("r.fecha = ?")
        parametros.append(fecha)

    consulta = """
        SELECT
            r.id,
            r.cancha_id,
            c.nombre AS cancha_nombre,
            c.deporte,
            c.precio_hora,
            r.cliente_nombre,
            r.cliente_telefono,
            r.fecha,
            r.hora,
            r.estado
        FROM reserva r
        JOIN cancha c ON c.id = r.cancha_id
    """
    if condiciones:
        consulta += " WHERE " + " AND ".join(condiciones)
    consulta += " ORDER BY r.fecha ASC, r.hora ASC, r.id ASC"

    conexion = obtener_conexion()
    try:
        filas = conexion.execute(consulta, parametros).fetchall()
        return jsonify([dict(fila) for fila in filas])
    finally:
        conexion.close()


@app.post("/api/reservas")
def crear_reserva():
    """Crea una reserva despues de ejecutar todas las validaciones requeridas."""
    if reservar_actualmente_bloqueado():
        return respuesta_error(
            "El servidor esta en modo solo lectura. No se permiten altas.", 403
        )

    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return respuesta_error("El cuerpo de la solicitud debe ser JSON.", 400)

    campos_obligatorios = (
        "cancha_id",
        "cliente_nombre",
        "cliente_telefono",
        "fecha",
        "hora",
    )
    faltantes = [campo for campo in campos_obligatorios if campo not in datos]
    if faltantes:
        return respuesta_error(
            "Faltan campos obligatorios: " + ", ".join(faltantes) + ".", 400
        )

    cancha_id = datos["cancha_id"]
    cliente_nombre = datos["cliente_nombre"]
    cliente_telefono = datos["cliente_telefono"]
    fecha = datos["fecha"]
    hora = datos["hora"]

    if isinstance(cancha_id, bool) or not isinstance(cancha_id, int):
        return respuesta_error("cancha_id debe ser un numero entero.", 400)
    if not isinstance(cliente_nombre, str) or not cliente_nombre.strip():
        return respuesta_error("cliente_nombre es obligatorio.", 400)
    if not isinstance(cliente_telefono, str) or not cliente_telefono.strip():
        return respuesta_error("cliente_telefono es obligatorio.", 400)
    if not validar_fecha(fecha):
        return respuesta_error("fecha debe tener formato YYYY-MM-DD.", 400)
    if not validar_hora(hora):
        return respuesta_error(
            "La hora debe estar entre "
            f"{config.HORARIO_APERTURA}:00 y "
            f"{config.HORARIO_CIERRE - 1}:00.",
            400,
        )

    conexion = obtener_conexion()
    try:
        cancha = conexion.execute(
            "SELECT id FROM cancha WHERE id = ?", (cancha_id,)
        ).fetchone()
        if cancha is None:
            return respuesta_error("La cancha especificada no existe.", 404)

        cantidad = conexion.execute(
            "SELECT COUNT(*) FROM reserva WHERE fecha = ?", (fecha,)
        ).fetchone()[0]
        if cantidad >= config.MAX_RESERVAS_POR_DIA:
            return respuesta_error(
                f"Se alcanzo el cupo diario de {config.MAX_RESERVAS_POR_DIA} reservas "
                f"para la fecha {fecha}.",
                400,
            )

        ocupada = conexion.execute(
            """
            SELECT id FROM reserva
            WHERE cancha_id = ? AND fecha = ? AND hora = ?
              AND estado != 'Cancelada'
            """,
            (cancha_id, fecha, hora),
        ).fetchone()
        if ocupada is not None:
            return respuesta_error(
                "La cancha ya esta ocupada en esa fecha y hora.", 400
            )

        cursor = conexion.execute(
            """
            INSERT INTO reserva
                (cancha_id, cliente_nombre, cliente_telefono, fecha, hora, estado)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                cancha_id,
                cliente_nombre.strip(),
                cliente_telefono.strip(),
                fecha,
                hora,
                datos.get("estado", "Confirmada"),
            ),
        )
        conexion.commit()

        reserva = conexion.execute(
            """
            SELECT r.id, r.cancha_id, c.nombre AS cancha_nombre, c.deporte,
                   c.precio_hora, r.cliente_nombre, r.cliente_telefono,
                   r.fecha, r.hora, r.estado
            FROM reserva r
            JOIN cancha c ON c.id = r.cancha_id
            WHERE r.id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        return jsonify(dict(reserva)), 201
    finally:
        conexion.close()


@app.put("/api/reservas/<int:id>")
def actualizar_reserva(id):
    """Actualiza parcial o totalmente una reserva existente."""
    if reservar_actualmente_bloqueado():
        return respuesta_error(
            "El servidor esta en modo solo lectura. No se permiten modificaciones.",
            403,
        )

    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return respuesta_error("El cuerpo de la solicitud debe ser JSON.", 400)

    campos_permitidos = {
        "cancha_id",
        "cliente_nombre",
        "cliente_telefono",
        "fecha",
        "hora",
        "estado",
    }
    cambios = {clave: valor for clave, valor in datos.items() if clave in campos_permitidos}
    if not cambios:
        return respuesta_error("No se proporcionaron campos modificables.", 400)

    conexion = obtener_conexion()
    try:
        actual = conexion.execute(
            "SELECT * FROM reserva WHERE id = ?", (id,)
        ).fetchone()
        if actual is None:
            return respuesta_error("Reserva no encontrada.", 404)

        cancha_id = cambios.get("cancha_id", actual["cancha_id"])
        cliente_nombre = cambios.get("cliente_nombre", actual["cliente_nombre"])
        cliente_telefono = cambios.get("cliente_telefono", actual["cliente_telefono"])
        fecha = cambios.get("fecha", actual["fecha"])
        hora = cambios.get("hora", actual["hora"])
        estado = cambios.get("estado", actual["estado"])

        if isinstance(cancha_id, bool) or not isinstance(cancha_id, int):
            return respuesta_error("cancha_id debe ser un numero entero.", 400)
        if not isinstance(cliente_nombre, str) or not cliente_nombre.strip():
            return respuesta_error("cliente_nombre es obligatorio.", 400)
        if not isinstance(cliente_telefono, str) or not cliente_telefono.strip():
            return respuesta_error("cliente_telefono es obligatorio.", 400)
        if not validar_fecha(fecha):
            return respuesta_error("fecha debe tener formato YYYY-MM-DD.", 400)
        if not validar_hora(hora):
            return respuesta_error(
                "La hora debe estar entre "
                f"{config.HORARIO_APERTURA}:00 y "
                f"{config.HORARIO_CIERRE - 1}:00.",
                400,
            )
        if not isinstance(estado, str) or estado not in (
            "Confirmada",
            "Completada",
            "Cancelada",
        ):
            return respuesta_error(
                "estado debe ser Confirmada, Completada o Cancelada.", 400
            )

        if conexion.execute(
            "SELECT id FROM cancha WHERE id = ?", (cancha_id,)
        ).fetchone() is None:
            return respuesta_error("La cancha especificada no existe.", 404)

        cantidad = conexion.execute(
            "SELECT COUNT(*) FROM reserva WHERE fecha = ? AND id != ?", (fecha, id)
        ).fetchone()[0]
        if fecha != actual["fecha"] and cantidad >= config.MAX_RESERVAS_POR_DIA:
            return respuesta_error(
                f"Se alcanzo el cupo diario de {config.MAX_RESERVAS_POR_DIA} reservas "
                f"para la fecha {fecha}.",
                400,
            )

        ocupada = conexion.execute(
            """
            SELECT id FROM reserva
            WHERE cancha_id = ? AND fecha = ? AND hora = ? AND id != ?
              AND estado != 'Cancelada'
            """,
            (cancha_id, fecha, hora, id),
        ).fetchone()
        if estado != "Cancelada" and ocupada is not None:
            return respuesta_error(
                "La cancha ya esta ocupada en esa fecha y hora.", 400
            )

        conexion.execute(
            """
            UPDATE reserva
            SET cancha_id = ?, cliente_nombre = ?, cliente_telefono = ?,
                fecha = ?, hora = ?, estado = ?
            WHERE id = ?
            """,
            (
                cancha_id,
                cliente_nombre.strip(),
                cliente_telefono.strip(),
                fecha,
                hora,
                estado,
                id,
            ),
        )
        conexion.commit()

        reserva = conexion.execute(
            """
            SELECT r.id, r.cancha_id, c.nombre AS cancha_nombre, c.deporte,
                   c.precio_hora, r.cliente_nombre, r.cliente_telefono,
                   r.fecha, r.hora, r.estado
            FROM reserva r
            JOIN cancha c ON c.id = r.cancha_id
            WHERE r.id = ?
            """,
            (id,),
        ).fetchone()
        return jsonify(dict(reserva))
    finally:
        conexion.close()


@app.delete("/api/reservas/<int:id>")
def eliminar_reserva(id):
    """Elimina definitivamente una reserva por su identificador."""
    if reservar_actualmente_bloqueado():
        return respuesta_error(
            "El servidor esta en modo solo lectura. No se permiten eliminaciones.",
            403,
        )

    conexion = obtener_conexion()
    try:
        reserva = conexion.execute(
            "SELECT id FROM reserva WHERE id = ?", (id,)
        ).fetchone()
        if reserva is None:
            return respuesta_error("Reserva no encontrada.", 404)

        conexion.execute("DELETE FROM reserva WHERE id = ?", (id,))
        conexion.commit()
        return jsonify({"mensaje": f"Reserva {id} eliminada correctamente."})
    finally:
        conexion.close()


@app.errorhandler(404)
def ruta_no_encontrada(error):
    """Devuelve JSON cuando se solicita una ruta inexistente."""
    return respuesta_error("Ruta no encontrada.", 404)


if __name__ == "__main__":
    inicializar_base_datos()
    app.run(host="127.0.0.1", port=5000, debug=True)
