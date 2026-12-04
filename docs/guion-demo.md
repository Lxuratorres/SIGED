# Guion de la demostración (4 minutos)

Antes de empezar: `DEMO_TIME_FACTOR=60` en `.env`, sistema corriendo y el tablero abierto en http://localhost:5173.

| Minuto | Quién habla | Qué se muestra |
|---|---|---|
| 0:00 | Integrante 1 | El problema: camas vacías que no se pueden usar. Ejemplo: alta a las 8:00, cama lista a las 16:30 |
| 0:40 | Integrante 2 | **Mapa de camas**: 20 camas por colores. Clic en una cama ocupada: egreso probable y "a más tardar" de la IA |
| 1:10 | Integrante 2 | Rol **Médico**: marcar "Alta probable 24–48 h" y ver cómo cambia la predicción |
| 1:40 | Integrante 3 | Cama **H-315** en "Alta médica" con alerta roja: lleva más de 2 h sin facturar. Mostrar la pestaña **Alertas** (y el mensaje en Telegram si está configurado) |
| 2:00 | Integrante 3 | Cambiar de rol y avanzar la cama: Facturación → Enfermería → Servicios generales → Mantenimiento. Mostrar la **trazabilidad** con hora y responsable |
| 2:40 | Integrante 1 | **Reservas**: asignar cama a la cirugía CX-2026-0457. **Pronóstico**: balance de camas a 24 y 48 h |
| 3:10 | Integrante 1 | **Simulación**: con 100 camas, bajar de 8,5 h a 5,5 h el tiempo de alta a cama lista recupera unas 58 horas-cama diarias (≈ 2,4 camas) y reduce la espera de cama (correr `simulation/simulacion_camas.py`) |
| 3:40 | Integrante 2 | Cierre: integración por FHIR, código abierto, escalable a todo el servicio. Siguiente paso: piloto con datos reales |

Aclarar siempre ante el jurado: los pacientes y los datos del prototipo son ficticios, y los números de la simulación dependen de supuestos que se reemplazan con la línea base real en el piloto.
