# SIGED – Sistema Inteligente de Gestión de Camas

Prototipo funcional para el reto **"Optimización de la capacidad instalada hospitalaria"** de Clínica Medihelp (RETOTECHCUEE).

Después de la reunión de validación con la clínica, SIGED se enfoca en esto:

1. **Trazabilidad del paciente** desde que llega a portería hasta que sale, en cirugía ambulatoria y en hospitalización.
2. **Registro automático**: los puntos del recorrido llegan desde antenas RFID/BLE y desde el HIS (mensajes HL7 v2). El personal solo interviene en las excepciones.
3. **Cuellos de botella**: un tablero con el tiempo de cama que se está perdiendo hoy por retrasos y los 3 pasos que más se pasan de su tiempo máximo (con semáforo). El detalle por paso se abre solo si se necesita.
4. **Trabajo en paralelo**: facturación adelanta la cuenta mientras se prepara el alta.
5. **Predicción de la fecha de egreso** como complemento para planear (la clínica indicó que no es obligatoria).

> Todos los pacientes del prototipo son **ficticios**. Las antenas y el HIS se **simulan**: el prototipo no se ha conectado a equipos reales de la clínica. Los tiempos máximos, los nombres de los lectores y los historiales son datos de demostración.

---

## Qué incluye

| Módulo | Dónde está | Qué hace |
|---|---|---|
| Recorrido del paciente | `backend/app/recorrido.py`, `models.py` (`EventoPaciente`) | Rutas, puntos, lectores y tiempos máximos; cada punto queda con hora y fuente |
| Captura automática | `POST /api/lecturas`, `backend/app/hl7v2.py` | Lecturas de antenas RFID/BLE y mensajes HL7 v2 (ADT A01/A02/A03/A04/A16, DFT P03) |
| Simulador | `POST /api/simulador/llegada`, `/api/simulador/siguiente` | Genera las lecturas que en el piloto envían las antenas y el HIS |
| Ciclo de vida de la cama | `backend/app/estados.py` | 9 estados, quién registra cada uno y tiempos máximos (SLA) |
| Cama automática | `backend/app/servicios.py` (`registrar_punto`) | El alta, la facturación y la salida del paciente mueven la cama sin que nadie pulse un botón |
| Cuellos de botella | `GET /api/cuellos` | Tiempo de cama perdido hoy, los 3 cuellos de botella y el promedio de cada paso frente a su máximo |
| Trabajo en paralelo | `POST /api/pacientes/{id}/prefactura` | Si la cuenta está lista antes del alta, la cama pasa directo a "Facturada" |
| Alertas | `backend/app/servicios.py`, `frontend/src/components/Notificaciones.jsx` | Revisión automática de tiempos máximos + centro de notificaciones propio (campana, avisos en el dispositivo y escalamiento a Coordinación) |
| Predicción de estancia (complemento) | `backend/ml/` | Modelos P50 (probable) y P80 (a más tardar), reentrenables |
| Pronóstico 24 y 48 h | `GET /api/pronostico` | Camas que se liberan vs. cirugías, traslados de UCI y remisiones |
| Reservas tipo hotel | `/api/reservas` | Reserva de cama o de quirófano + cama, con paciente, médico responsable y elección de la cama |
| Integración FHIR | `backend/app/fhir.py` | Alternativa: recibe hospitalizaciones en formato HL7 FHIR R4 (`Encounter`) |
| Tablero | `frontend/` | Recorrido, mapa de camas, cuellos de botella, alertas, reservas, pronóstico e indicadores |
| Simulación del impacto | `simulation/simulacion_camas.py` | Cuánto baja la espera de cama al reducir los tiempos de rotación |
| Pruebas | `backend/tests/` | Pruebas automáticas (pytest) |

## Tecnologías

Python 3.12 · FastAPI · SQLAlchemy · PostgreSQL (o SQLite en local) · HL7 v2 · scikit-learn · SimPy · React 18 + Vite · Docker Compose

---

## Opción A: correrlo con Docker (recomendada)

Requisito: tener **Docker Desktop** instalado y abierto.

1. Copiar la configuración de ejemplo:
   ```bash
   cp .env.example .env
   ```
2. Levantar todo:
   ```bash
   docker compose up --build
   ```
3. Abrir en el navegador:
   - Tablero: http://localhost:5173
   - Documentación de la API: http://localhost:8000/docs

Cada vez que el backend arranca, se cargan de nuevo los datos de demostración (20 camas).

## Opción B: correrlo sin Docker

Requisitos: Python 3.11 o superior y Node.js 20 o superior.

**Terminal 1 – backend**
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    |    Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
python ml/entrenar.py
python seed.py
uvicorn app.main:app --reload
```

Si ya tenía una base de datos de una versión anterior, vuelva a correr `python seed.py` antes de iniciar: la tabla de pacientes tiene campos nuevos (nombre y sexo de demostración).

**Terminal 2 – frontend**
```bash
cd frontend
npm install
npm run dev
```

Abrir http://localhost:5173

**Pruebas**
```bash
cd backend
pytest -q
```

**Simulación del impacto**
```bash
pip install simpy
python simulation/simulacion_camas.py
```

---

## Inicio de sesión

Cada persona entra con su correo y su contraseña. SIGED reconoce su rol y muestra solo las secciones de su área; el servidor también valida qué puede registrar cada rol.

El prototipo incluye una cuenta de demostración por rol, definidas en `backend/app/auth.py`. La contraseña se configura con `CLAVE_DEMO` (ver `.env.example`).

## Cómo usar la demostración

1. **Recorrido del paciente** (pantalla inicial): cada paciente aparece con su línea de tiempo, la hora de cada punto y la fuente del registro (RFID, BLE o HIS). Los que superan el tiempo máximo salen primero y en rojo.
2. Con **+ Llegada a portería** entra un paciente nuevo de cirugía ambulatoria. Con **Siguiente lectura** (o **Simulación automática**) avanza el recorrido como si lo hicieran las antenas y el HIS.
3. En **Probar las entradas automáticas** se puede enviar a mano una lectura de antena o un mensaje HL7 v2 y ver la respuesta (ACK).
4. En **Mapa de camas**, la cama **H-315** arranca en "Alta médica" con más de 2 horas: ya tiene una **alerta** para Facturación. Si se simula la siguiente lectura de ese paciente (P-0015), la cama avanza sola.
5. **Trabajo en paralelo**: en una cama en "Egreso probable" (H-313 o H-314), con el rol Facturación, pulsar *Iniciar prefactura* y *Cuenta lista*. Luego, con el rol Médico, registrar *Alta médica*: la cama pasa directo a "Facturada".
6. En **Cuellos de botella** se ve el tiempo de cama perdido hoy y los 3 pasos que más se pasan de su tiempo máximo. En los datos de demostración el primero es la facturación de la cuenta.
7. El **rol** lo da la cuenta con la que se inicia sesión (ver *Inicio de sesión*). Los botones del mapa de camas quedan para las excepciones; cada rol solo puede registrar sus propios pasos.
8. Para que las alertas aparezcan rápido en la demo, en `.env` poner `DEMO_TIME_FACTOR=60` (cada minuto de tiempo máximo dura 1 segundo).

El guion completo para presentar al jurado está en [`docs/guion-demo.md`](docs/guion-demo.md).

## Escáner de manillas en el celular

Se abre con **Abrir escáner** en la pantalla inicial o directo en `/#escaner`. No hay que elegir la ubicación: cada lectura lleva al paciente al siguiente punto de su ruta y el tablero lo muestra en cerca de un segundo.

- **Simulación:** el botón ESCANEAR envía la lectura del paciente elegido. "Manilla nueva" recibe a un paciente en Portería.
- **Tarjeta NFC:** lee el número de serie de una tarjeta o manilla real. La primera lectura la vincula a un paciente nuevo; cuando ese paciente sale, la tarjeta queda libre.

- **Cámara QR:** respaldo por si falla la manilla. El QR sale en **Ver QR**, en la tarjeta de cada paciente, y solo lleva su código. La cámara puede moverse con el paciente (registra el siguiente paso) o quedar fija en un punto (registra ese punto y nunca lo devuelve a uno anterior). En el PC funciona con `http://localhost:5173`; en el celular necesita `https://`.

La simulación, la tarjeta y la cámara móvil usan `POST /api/lecturas` sin `lector`. Las cámaras fijas envían `CAM-<PUNTO>`, por ejemplo `CAM-QUIROFANO`. Las antenas fijas siguen enviando su `lector`. Una segunda lectura de la misma manilla antes de 2 segundos no avanza al paciente (`ESPERA_RELECTURA_SEG`).

**Requisitos para NFC:** Chrome en Android, NFC encendido, tarjeta de 13,56 MHz (las de 125 kHz no las lee ningún celular) y una dirección `https://`. En VS Code: pestaña **Puertos → Reenviar un puerto → 5173** y abrir en el celular la dirección que aparece.

En el piloto, el alta médica y la facturación deben llegar del HIS y no de un escaneo.

## Llamada al encargado

En **Alertas**, Coordinación puede tocar **Llamar al encargado**. SIGED pregunta qué está pasando, guarda la respuesta, reconoce la causa y muestra una recomendación. Abajo quedan las causas más repetidas por paso.

En esta versión la llamada es **simulada**: no marca a ningún teléfono ni tiene costo, la voz es la del navegador y el encargado responde hablando por el micrófono (Chrome o Edge, con internet; el navegador envía ese audio a su servicio de reconocimiento de voz). Las causas se reconocen por palabras clave (`backend/app/llamadas.py`). La pregunta menciona la cama y la tarea, nunca al paciente.

**Si no contesta o no puede hablar**, la pregunta queda en las alertas de su área (campana y pestaña Alertas) y responde cuando tenga tiempo. Coordinación elige cuántas veces llamar antes de dejarla (de 1 a 5; por defecto, 1). En la simulación, cada intento espera 8 segundos a que alguien toque **Contestar**.

### Llamada real al celular (Speko)

1. Crear una clave de API en Speko.
2. Crear el archivo `backend/.env` (no se sube a GitHub):
   ```
   SPEKO_API_KEY=la_clave
   SPEKO_TELEFONO=+573001234567
   SPEKO_AGENTE=agent_el_id_del_agente
   ```
   `SPEKO_AGENTE` es el agente de voz que conversa. Tiene que ser de la **misma cuenta** de Speko que la clave; si no, Speko rechaza la llamada.
3. Iniciar el backend con `uvicorn app.main:app --reload --env-file .env`.
4. En **Alertas**, cambiar **Llamada** de *Por el navegador* a *Al celular*. Siempre empieza en *Por el navegador* para no gastar saldo sin querer. Si el celular falla, **Continuar por el navegador** corta esa llamada y hace la misma pregunta con el micrófono del computador.

La respuesta se guarda con los mismos pasos de la simulada. Si contesta un buzón de voz, cuenta como no contestada. Si el agente le avisa a la persona que deja la pregunta en las alertas de SIGED (porque está ocupada), queda pendiente y no se registra como causa. Cada intento real tiene costo.

### Telegram (pendiente)

La base del bot está en `backend/app/telegram.py`, pero todavía no se usa.

## Enviar un mensaje HL7 v2 desde la terminal

```bash
curl -X POST http://localhost:8000/api/hl7/v2 -H "Content-Type: text/plain" --data-binary $'MSH|^~\\&|HOSVITAL|MEDIHELP|SIGED|MEDIHELP|20261212080000||ADT^A16|MSG0001|P|2.5\rPID|1||P-0001^^^MEDIHELP\rPV1|1|I|'
```

Ese mensaje (egreso pendiente) registra el alta médica del paciente P-0001 y pone su cama en "Alta médica". En Windows, ejecute el comando en Git Bash o use el panel **Probar las entradas automáticas** del tablero.

## Del prototipo al piloto: qué falta comprobar con la clínica

- Que Hosvital v2 pueda enviar los mensajes HL7 v2 de admisión, traslado y egreso, o que se pueda leer la base DB2 del AS400 en modo solo lectura.
- Que las antenas RFID y las balizas BLE cubran portería, cirugía y hospitalización, y qué manilla llevaría el paciente.
- Los tiempos máximos reales de cada paso, acordados con cada área.

## Reentrenar el modelo de predicción con datos reales

```bash
cd backend
python ml/entrenar.py --sparcs ruta/al/archivo_sparcs.csv   # dataset público SPARCS (Nueva York)
python ml/entrenar.py --csv ruta/a/datos_clinica.csv        # datos anonimizados en formato SIGED
```

Formato SIGED: `edad, grupo_diagnostico, severidad, tipo_ingreso, procedimiento_quirurgico, estancia_dias`

## Notificaciones

SIGED tiene su propio sistema de notificaciones, sin aplicaciones externas:

1. **Campana en la cabecera:** cada área ve solo las alertas que le corresponden (por ejemplo, Facturación ve las cuentas pendientes).
2. **Avisos en el dispositivo:** desde la campana, "Activar avisos en este dispositivo" muestra la alerta en el celular o computador. Los avisos nunca llevan datos del paciente, solo la cama y la tarea.
3. **Trazabilidad:** al tocar una alerta queda registrado quién la vio y cuándo.
4. **Escalamiento:** si una alerta sigue abierta después de `ESCALAMIENTO_MINUTOS` (30 por defecto), también le llega a Coordinación de hospitalización.

Los avisos del dispositivo funcionan mientras SIGED está abierto (en una pestaña o instalado como aplicación). Para recibirlos con la aplicación cerrada, en el piloto se agregan notificaciones push, que necesitan HTTPS y salida a internet desde el servidor.

## Colores

El tablero usa la paleta de Clínica Medihelp: verde azulado `#00838F` como color principal y morado `#5A3C81` en botones y acentos. Los tiempos se muestran sin decimales (por ejemplo, 8 h 30 min o 2 días 22 h).

## Seguridad y datos

- En el piloto no se guardan nombres ni documentos: cada paciente se identifica con un código (`P-0001`).
- En el piloto, el nombre y el documento de los pacientes de una reserva se consultan en el HIS cuando se necesitan.
- En este prototipo los pacientes, sus documentos y los médicos son **ficticios**; los pacientes también tienen nombre, edad y sexo ficticios, solo para que la demostración se entienda mejor. Esos datos se generan en `backend/app/nombres_demo.py` y no se usan en el piloto.
- Cada acción queda auditada (usuario, rol, fecha).
- Los secretos van en `.env`, que no se sube al repositorio.
- Pendiente para el piloto: cuentas reales en lugar de las de demostración (`CUENTAS_DEMO=0`), límite de intentos de inicio de sesión, autenticación de las entradas automáticas (antenas, HL7 y FHIR) y cifrado HTTPS (`COOKIE_SEGURA=1`), conforme a la Ley 1581 de 2012.

## Estructura

```
siged/
├── backend/          API FastAPI, base de datos, IA y pruebas
│   ├── app/          lógica de SIGED
│   ├── ml/           datos sintéticos y entrenamiento del modelo
│   ├── tests/        pruebas automáticas
│   └── seed.py       datos de demostración
├── frontend/         tablero React (PWA)
├── simulation/       simulación SimPy del impacto
├── docs/             arquitectura y guion de la demo
└── docker-compose.yml
```

## Equipo

Estudiantes de Ingeniería de Sistemas y Computación – Universidad Tecnológica de Bolívar (UTB):
Kevin José Guerrero · Jorge Morales Blanco · Laura Marcela Torres Pereira
