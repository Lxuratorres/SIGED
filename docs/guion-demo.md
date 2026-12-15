# Guion de la demostración (4 minutos)

Antes de empezar: `DEMO_TIME_FACTOR=60` en `.env`, sistema corriendo y el tablero abierto en http://localhost:5173 con la sesión de Coordinación. Para el minuto 2:10, dejar abiertas las sesiones de Facturación y Médico en otros navegadores o en incógnito.

| Minuto | Quién habla | Qué se muestra |
|---|---|---|
| 0:00 | Integrante 1 | El problema: la clínica no sabe en qué paso se pierde el tiempo. Ejemplo: alta a las 8:00, cama lista a las 16:30 |
| 0:35 | Integrante 2 | **Recorrido del paciente**: cada paciente desde portería hasta la salida, con hora y fuente (RFID, BLE, HIS). Los dos primeros están fuera de tiempo |
| 1:05 | Integrante 2 | **+ Llegada a portería** y **Siguiente lectura**: el recorrido avanza solo, sin que el personal registre nada. Enviar un mensaje HL7 v2 de ejemplo y mostrar la respuesta |
| 1:40 | Integrante 3 | **Mapa de camas**: la cama H-315 tiene una alerta porque lleva más de 2 h sin facturar. Simular la siguiente lectura del paciente P-0015: la cama pasa sola a "Facturada" |
| 2:10 | Integrante 3 | **Trabajo en paralelo**: en H-313, Facturación adelanta la cuenta; cuando el Médico da el alta, la cama no espera a facturación |
| 2:40 | Integrante 1 | **Cuellos de botella**: tiempo promedio de cada paso frente a su máximo. En los datos de demostración, el cuello es la facturación de la cuenta |
| 3:15 | Integrante 1 | **Complementos**: fecha probable de egreso (el médico confirma o ajusta), pronóstico a 24 y 48 h y reservas |
| 3:40 | Integrante 2 | Cierre: se integra con el HIS por HL7 v2 y usa las antenas que la clínica ya tiene. Siguiente paso: piloto con una ruta real |

Aclarar siempre ante el jurado:

- Los pacientes y los datos del prototipo son ficticios.
- Las antenas y el HIS se simulan; el prototipo no se ha conectado a equipos reales de la clínica.
- El cuello de botella que se muestra sale de datos de demostración. El real se conoce con los registros de la clínica en el piloto.
