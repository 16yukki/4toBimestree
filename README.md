# 4toBimestre

Aplicacion web completa desarrollada con Python y Flask para administrar reservas de
canchas de Futbol, Basquet y Tenis. Utiliza SQLite nativo y expone una API REST JSON.

## Estructura

```text
4toBimestre/
|-- app.py
|-- config.py
|-- requirements.txt
|-- reservas.db
|-- templates/
|   `-- index.html
`-- README.md
```

- `config.py`: parametros editables del servidor.
- `app.py`: inicializacion, persistencia, API REST y pagina principal.
- `templates/index.html`: interfaz responsiva con Bootstrap y JavaScript `fetch`.
- `reservas.db`: base SQLite creada automaticamente al iniciar.

## Instalacion y ejecucion

1. Instale Flask:

   ```powershell
   pip install -r requirements.txt
   ```

2. Inicie el servidor desde la carpeta del proyecto:

   ```powershell
   python app.py
   ```

3. Abra `http://127.0.0.1:5000` en el navegador.

## Configuracion

Edite `config.py` y reinicie `python app.py`:

- `MODO_SOLO_LECTURA = False`: permite altas, modificaciones y bajas; con `True`,
  bloquea esas operaciones con HTTP 403.
- `MAX_RESERVAS_POR_DIA = 5`: limite total de reservas por fecha.
- `HORARIO_APERTURA = 8`: primera hora disponible.
- `HORARIO_CIERRE = 23`: limite exclusivo; la ultima hora disponible es 22.

## API REST

| Metodo | Ruta | Funcion |
|---|---|---|
| GET | `/api/config` | Configuracion del servidor |
| GET | `/api/canchas` | Lista de canchas |
| GET | `/api/reservas` | Lista reservas |
| GET | `/api/reservas?deporte=Tenis` | Filtra por deporte |
| GET | `/api/reservas?fecha=2026-12-08` | Filtra por fecha |
| POST | `/api/reservas` | Crea una reserva |
| PUT | `/api/reservas/<id>` | Actualiza datos o estado |
| DELETE | `/api/reservas/<id>` | Elimina una reserva |

Ejemplo de cuerpo JSON para `POST`:

```json
{
  "cancha_id": 1,
  "cliente_nombre": "Ana Lopez",
  "cliente_telefono": "595981000000",
  "fecha": "2026-12-08",
  "hora": 18
}
```

Ejemplo de cuerpo JSON para `PUT`:

```json
{
  "estado": "Completada"
}
```
