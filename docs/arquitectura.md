# Arquitectura de SIGED

```mermaid
flowchart LR
    HIS["HIS de la clínica<br/>(simulado con FHIR)"] -- "Encounter FHIR R4" --> API
    Personal["Personal en celular o PC<br/>(PWA React)"] -- "un toque por estado" --> API
    API["API SIGED<br/>FastAPI"] --> DB[("PostgreSQL<br/>camas, eventos,<br/>reservas, alertas")]
    API --> IA["Modelo de estancia<br/>P50 / P80"]
    API -- "revisión de tiempos máximos" --> Alertas["Alertas<br/>Telegram + tablero"]
    API --> Tablero["Tablero: mapa de camas,<br/>pronóstico 24/48 h,<br/>reservas, indicadores"]
```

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

## Cómo funciona la predicción

1. Al ingresar el paciente, el modelo calcula la estancia total **P50** (lo más probable) y **P80** (a más tardar: 8 de cada 10 pacientes salen antes).
2. Cada día se recalculan los días restantes según los días que ya lleva hospitalizado.
3. Si el médico marca "alta probable 24–48 h" o "complicado", la predicción se ajusta. El médico siempre tiene la última palabra.
4. Para el pronóstico de camas, se suma la probabilidad de egreso de cada paciente en las próximas 24 y 48 horas.

## Del prototipo al piloto

| Hoy (prototipo) | Piloto en la clínica |
|---|---|
| Datos sintéticos | Datos históricos anonimizados de Medihelp |
| HIS simulado con FHIR | Conector al HIS real (FHIR, HL7 v2 o vistas de solo lectura) |
| Rol elegido en pantalla | Inicio de sesión con roles (JWT) |
| SQLite o PostgreSQL local | Servidor de la clínica o nube con HTTPS |
