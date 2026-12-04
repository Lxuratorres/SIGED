"""Simulación de eventos discretos (SimPy): ¿cuánto gana la clínica si reduce el tiempo
entre el alta médica y la cama disponible?

Compara dos escenarios con la MISMA demanda de pacientes:
  - Actual:  el tiempo entre alta y cama lista es de ~8,5 horas
  - SIGED:   ese tiempo baja a ~5,5 horas (alertas + coordinación)

Todos los parámetros son supuestos editables: el reto no publica el número de camas ni
los tiempos reales de Medihelp. En el piloto se reemplazan por la línea base medida.

Uso:
    python simulacion_camas.py
    python simulacion_camas.py --camas 120 --llegadas-dia 22 --actual 8.5 --siged 5.5
"""
import argparse
import random
import statistics

import simpy


def simular(camas, llegadas_dia, estancia_media_dias, rotacion_horas, dias, semilla):
    rng = random.Random(semilla)
    env = simpy.Environment()
    recurso = simpy.Resource(env, capacity=camas)
    esperas, horas_cama_usadas = [], [0.0]
    lam = llegadas_dia / 24  # pacientes por hora

    def liberar(req, horas):
        yield env.timeout(horas)  # cama ocupada por trámites, limpieza y alistamiento
        recurso.release(req)

    def paciente():
        llegada = env.now
        req = recurso.request()
        yield req
        esperas.append(env.now - llegada)
        estancia = rng.lognormvariate(mu=0, sigma=0.5) * estancia_media_dias * 24 / 1.133
        yield env.timeout(estancia)
        rot = max(0.5, rng.gauss(rotacion_horas, rotacion_horas * 0.25))
        horas_cama_usadas[0] += estancia + rot
        env.process(liberar(req, rot))

    def llegadas():
        while True:
            yield env.timeout(rng.expovariate(lam))
            env.process(paciente())

    env.process(llegadas())
    calentamiento = 30 * 24
    env.run(until=(dias + 30) * 24)
    esperas = esperas[int(len(esperas) * calentamiento / env.now):]
    return {
        "pacientes_atendidos": len(esperas),
        "espera_promedio_h": statistics.mean(esperas),
        "pct_espera_mas_4h": 100 * sum(e > 4 for e in esperas) / len(esperas),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camas", type=int, default=100)
    ap.add_argument("--llegadas-dia", type=float, default=19.5)
    ap.add_argument("--estancia-dias", type=float, default=4.5)
    ap.add_argument("--actual", type=float, default=8.5, help="horas de alta a cama disponible hoy")
    ap.add_argument("--siged", type=float, default=5.5, help="horas de alta a cama disponible con SIGED")
    ap.add_argument("--dias", type=int, default=365)
    ap.add_argument("--repeticiones", type=int, default=5)
    a = ap.parse_args()

    resultados = {}
    for nombre, rot in (("Actual", a.actual), ("Con SIGED", a.siged)):
        corridas = [simular(a.camas, a.llegadas_dia, a.estancia_dias, rot, a.dias, s) for s in range(a.repeticiones)]
        resultados[nombre] = {k: statistics.mean(c[k] for c in corridas) for k in corridas[0]}

    horas_ahorradas_dia = (a.actual - a.siged) * a.llegadas_dia
    print(f"\nSupuestos: {a.camas} camas, {a.llegadas_dia} ingresos/día, estancia media {a.estancia_dias} días,"
          f" {a.dias} días simulados x {a.repeticiones} repeticiones\n")
    print(f"{'Indicador':<42}{'Actual':>12}{'Con SIGED':>12}")
    print("-" * 66)
    filas = [("Espera promedio por cama (horas)", "espera_promedio_h", "{:.1f}"),
             ("Pacientes que esperan más de 4 h (%)", "pct_espera_mas_4h", "{:.1f}")]
    for t, k, f in filas:
        print(f"{t:<42}{f.format(resultados['Actual'][k]):>12}{f.format(resultados['Con SIGED'][k]):>12}")
    print("-" * 66)
    print(f"Horas-cama recuperadas por día: {horas_ahorradas_dia:.0f}"
          f"  (= {horas_ahorradas_dia / 24:.1f} camas adicionales sin construir nada)\n")


if __name__ == "__main__":
    main()
