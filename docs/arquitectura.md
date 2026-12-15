# Arquitectura de SIGED

```mermaid
flowchart LR
    HIS["HIS de la clínica<br/>(simulado)"] -- "mensajes HL7 v2<br/>ADT y DFT" --> API
    Antenas["Antenas RFID y balizas BLE<br/>(simuladas)"] -- "lectura de la manilla" --> API
    Personal["Personal en celular o PC<br/>(PWA React)"] -- "solo excepciones" --> API
    API["API SIGED<br/>FastAPI"] --> DB[("PostgreSQL<br/>recorrido del paciente,<br/>camas, eventos, alertas")]
    API -- "tiempo por paso vs. máximo" --> Cuellos["Cuellos de botella"]
    API -- "revisión de tiempos máximos" --> Alertas["Notificaciones de SIGED<br/>campana + avisos en el dispositivo"]
    API --> IA["Complemento:<br/>modelo de estancia P50 / P80"]
    API --> Tablero["Tablero: recorrido, mapa de camas,<br/>cuellos de botella, alertas,<br/>reservas y pronóstico"]
```

## Recorrido del paciente

| Ruta | Puntos |
|---|---|
| Hospitalización | Portería → Admisión → Hospitalización → Alta médica → Facturación → Salida |
| Cirugía ambulatoria | Portería → Admisión → Preparación prequirúrgica → Cirugía → Recuperación → Alta médica → Facturación → Salida |

Cada punto queda con su hora y su fuente: antena RFID (portería y salida), baliza BLE (áreas internas) o mensaje del HIS.
Cuando el punto corresponde a un paso de la cama (alta médica, facturación, salida), la cama cambia de estado sola.

| Mensaje HL7 v2 | Punto que registra |
|---|---|
| ADT^A04 | Admisión |
| ADT^A01 | Hospitalización (asigna la cama de PV1-3) |
| ADT^A02 | Traslado: prequirúrgico, cirugía, recuperación u hospitalización, según PV1-3 |
| ADT^A16 | Alta médica |
| DFT^P03 | Facturación |
| ADT^A03 | Salida |

## Trabajo en paralelo

Facturación puede adelantar la cuenta desde que la cama está en "Egreso probable". Si la cuenta queda lista antes del alta médica,
la cama pasa directo de "Alta médica" a "Facturada" y no espera ese paso.

## Ciclo de vida de la cama

```mermaid
stateDiagram-v2
    [*] --> Disponible
    Disponible --> Reservada: Coordinación / Admisiones
    Disponible --> Ocupada: Admisiones (ingreso + predicción IA)
    Reservada --> Ocupada: Admisiones
    Reservada --> Disponible: se cancela la reserva
    Ocupada --> EgresoProbable: Médico
    EgresoProbable --> Ocupada: Médico
    Ocupada --> AltaMedica: Médico
    EgresoProbable --> AltaMedica: Médico
    AltaMedica --> Facturada: Facturación (máx. 2 h)
    Facturada --> PacienteSalio: Enfermería (máx. 1 h)
    PacienteSalio --> Limpieza: Servicios generales (máx. 30 min)
    Limpieza --> Alistamiento: Servicios generales (máx. 1 h)
    Alistamiento --> Disponible: Mantenimiento (máx. 45 min)
```

Los tiempos máximos son de ejemplo. En el piloto se acuerdan con cada área.

## Cómo funciona la predicción (complemento)

1. Al ingresar el paciente, el modelo calcula la estancia total **P50** (lo más probable) y **P80** (a más tardar: 8 de cada 10 pacientes salen antes).
2. Cada día se recalculan los días restantes según los días que ya lleva hospitalizado.
3. Si el médico marca "alta probable 24–48 h" o "complicado", la predicción se ajusta. El médico siempre tiene la última palabra.
4. Para el pronóstico de camas, se suma la probabilidad de egreso de cada paciente en las próximas 24 y 48 horas.

## Del prototipo al piloto

| Hoy (prototipo) | Piloto en la clínica |
|---|---|
| Datos sintéticos | Datos históricos anonimizados de Medihelp |
| HIS simulado (mensajes HL7 v2 de ejemplo) | Hosvital v2 por HL7 v2, o lectura de DB2 en AS400 en modo solo lectura |
| Antenas y balizas simuladas | Antenas RFID y balizas BLE que la clínica ya tiene |
| Tiempos máximos de ejemplo | Tiempos acordados con cada área |
| Inicio de sesión con cuentas de demostración, una por rol | Cuentas reales del personal de la clínica |
| SQLite o PostgreSQL local | Servidores Hyper-V de la clínica, con HTTPS |
