import { useEffect, useState } from 'react'
import { api } from '../api.js'

export default function Indicadores() {
  const [d, setD] = useState(null)
  useEffect(() => {
    const cargar = () => api.indicadores().then(setD).catch(() => {})
    cargar()
    const t = setInterval(cargar, 5000)
    return () => clearInterval(t)
  }, [])
  if (!d) return <p className="vacio">Cargando indicadores…</p>

  const kpis = [
    ['Ocupación', `${d.ocupacion_pct}%`],
    ['Horas de alta médica a cama disponible', d.horas_alta_a_disponible ?? '—'],
    ['Horas de salida del paciente a cama disponible', d.horas_salida_a_disponible ?? '—'],
    ['Alertas abiertas', d.alertas_abiertas],
    ['Egresos registrados', d.egresos_registrados],
  ]
  return (
    <section>
      <div className="kpis">
        {kpis.map(([t, v]) => <div key={t} className="kpi"><strong>{v}</strong><span>{t}</span></div>)}
      </div>
      <h3>Complemento: modelo de predicción de estancia</h3>
      <table className="tabla">
        <tbody>
          <tr><td>Datos de entrenamiento</td><td>{d.modelo.fuente} ({d.modelo.registros_entrenamiento} registros)</td></tr>
          <tr><td>Error promedio de la estancia probable</td><td>{d.modelo.error_medio_dias_p50} días</td></tr>
          <tr><td>Pacientes que salen antes del "a más tardar"</td><td>{Math.round(d.modelo.cobertura_p80 * 100)}% (meta: 80%)</td></tr>
        </tbody>
      </table>
    </section>
  )
}
