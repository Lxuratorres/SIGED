# SIGED – Sistema Inteligente de Gestión de camas hospitalarias

Prototipo funcional para el reto **"Optimización de la capacidad instalada hospitalaria"** de Clínica Medihelp (RETOTECHCUEE).

SIGED ataca dos frentes:

1. **Predecir** cuándo se liberará cada cama (IA que estima la estancia de cada paciente en rango: probable y "a más tardar").
2. **Acelerar** lo que pasa entre el alta médica y la cama lista (facturación, salida, limpieza, desinfección, alistamiento y mantenimiento), con trazabilidad y alertas por tiempos máximos.

> Todos los pacientes del prototipo son **ficticios**. El modelo se entrena con **datos sintéticos** y está listo para reentrenarse con datos reales (dataset público SPARCS o datos anonimizados de la clínica).

---

## Qué incluye

| Módulo | Dónde está | Qué hace |
|---|---|---|
| Ciclo de vida de la cama | `backend/app/estados.py` | 9 estados, quién registra cada uno y tiempos máximos (SLA) |
| Trazabilidad | `backend/app/models.py` (`EventoCama`) | Cada cambio queda con hora, usuario y rol |
| Alertas | `backend/app/servicios.py`, `alertas.py` | Revisión automática de tiempos máximos + aviso por Telegram |
| IA de estancia | `backend/ml/` | Modelos P50 (probable) y P80 (a más tardar), reentrenables |
| Actualización diaria | `POST /api/pacientes/{id}/evolucion` | El médico marca estable / alta probable 24–48 h / complicado |
| Pronóstico 24 y 48 h | `GET /api/pronostico` | Camas que se liberan vs. cirugías, traslados de UCI y remisiones |
| Reservas tipo hotel | `/api/reservas` | Reserva y asignación de camas |
| Integración HIS | `backend/app/fhir.py` | Recibe hospitalizaciones en formato HL7 FHIR R4 (`Encounter`) |
| Tablero | `frontend/` | Mapa de camas, pronóstico, reservas, alertas e indicadores |
| Simulación del impacto | `simulation/simulacion_camas.py` | Cuánto baja la espera de cama al reducir los tiempos de rotación |
| Pruebas | `backend/tests/` | 6 pruebas automáticas (pytest) |

## Tecnologías

Python 3.12 · FastAPI · SQLAlchemy · PostgreSQL (o SQLite en local) · scikit-learn · SimPy · React 18 + Vite · Docker Compose · Telegram Bot API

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

## Cómo usar la demostración

1. Arriba a la derecha se elige el **rol** (médico, facturación, servicios generales…). Cada rol solo puede registrar sus propios pasos.
2. En **Mapa de camas**, hacer clic en una cama muestra al paciente, la predicción de la IA y el botón del siguiente paso.
3. La cama **H-315** arranca en "Alta médica" con más de 2 horas: ya tiene una **alerta** para Facturación.
4. Para que las alertas aparezcan rápido en la demo, en `.env` poner `DEMO_TIME_FACTOR=60` (cada minuto de tiempo máximo dura 1 segundo).
5. En **Pronóstico** se ve el balance de camas a 24 y 48 h contra la demanda reservada.

El guion completo para presentar al jurado está en [`docs/guion-demo.md`](docs/guion-demo.md).

## Reentrenar la IA con datos reales

```bash
cd backend
python ml/entrenar.py --sparcs ruta/al/archivo_sparcs.csv   # dataset público SPARCS (Nueva York)
python ml/entrenar.py --csv ruta/a/datos_clinica.csv        # datos anonimizados en formato SIGED
```

Formato SIGED: `edad, grupo_diagnostico, severidad, tipo_ingreso, procedimiento_quirurgico, estancia_dias`

## Alertas por Telegram (opcional)

1. Crear un bot con **@BotFather** en Telegram y copiar el token en `TELEGRAM_BOT_TOKEN` del archivo `.env`.
2. Escribirle al bot desde la cuenta que recibirá las alertas y obtener el `chat_id` en `https://api.telegram.org/bot<TOKEN>/getUpdates`.
3. Poner ese número en la variable del rol, por ejemplo `TELEGRAM_CHAT_FACTURACION`.

Sin token, las alertas igual aparecen en el tablero.

## Seguridad y datos

- No se guardan nombres ni documentos: cada paciente se identifica con un código (`P-0001`).
- Cada acción queda auditada (usuario, rol, fecha).
- Los secretos van en `.env`, que no se sube al repositorio.
- Pendiente para el piloto: inicio de sesión con roles (JWT) y cifrado HTTPS, conforme a la Ley 1581 de 2012.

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
