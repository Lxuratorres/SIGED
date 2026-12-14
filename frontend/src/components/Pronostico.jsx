import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { fechaCorta } from './MapaCamas.jsx'

export default function Pronostico({ camas }) {
  const [datos, setDatos] = useState([])
  useEffect(() => { api.pronostico().then(setDatos).catch(() => {}) }, [camas])

  const proximos = camas
    .filter((c) => c.paciente)
    .sort((a, b) => a.paciente.prediccion.egreso_probable.localeCompare(b.paciente.prediccion.egreso_probable))
    .slice(0, 8)

  return (
    <section>
      <div className="tarjetas">
        {datos.map((d) => {
          const cirugias = d.demanda_por_tipo?.cirugia || 0
          const uci = d.demanda_por_tipo?.uci || 0
          const remisiones = d.demanda_por_tipo?.remision || 0
          const urgencias = d.demanda_por_tipo?.urgencias || 0
          return (
            <div key={d.horas} className={`tarjeta ${d.balance < 0 ? 'negativa' : 'positiva'}`}>
              <h3>Próximas {d.horas} horas</h3>
              <table>
                <tbody>
                  <tr><td>Camas disponibles ahora</td><td><strong>{d.disponibles_ahora}</strong></td></tr>
                  <tr><td>Liberaciones esperadas (IA)</td><td className="positivo">+{d.liberaciones_esperadas}</td></tr>
                  <tr><td>Cirugías programadas</td><td>ocuparán {cirugias}</td></tr>
                  <tr><td>Traslados desde UCI</td><td>ocuparán {uci}</td></tr>
                  <tr><td>Remisiones</td><td>ocuparán {remisiones}</td></tr>
                  {urgencias > 0 && <tr><td>Ingresos desde Urgencias</td><td>ocuparán {urgencias}</td></tr>}
                  <tr className="total">
                    <td>Balance neto</td>
                    <td>{d.balance > 0 ? `+${d.balance}` : d.balance}</td>
                  </tr>
                </tbody>
              </table>
              <p className="nota">
                {d.balance < 0
                  ? 'Alerta: la demanda supera las camas esperadas. Acelerar egresos o reprogramar.'
                  : 'Hay margen para aceptar remisiones adicionales.'}
              </p>
            </div>
          )
        })}
      </div>

      <h3>Pacientes con egreso más próximo</h3>
      <table className="tabla">
        <thead>
          <tr>
            <th>Cama</th>
            <th>Paciente</th>
            <th>Diagnóstico</th>
            <th>Egreso probable</th>
            <th>A más tardar</th>
            <th>Evolución</th>
          </tr>
        </thead>
        <tbody>
          {proximos.map((c) => {
            const p = c.paciente
            const nombre = p.nombre || p.codigo
            return (
              <tr key={c.id}>
                <td>{c.codigo}</td>
                <td>{nombre}{p.edad != null ? ` (${p.edad}a)` : ''}</td>
                <td>{p.grupo_diagnostico}</td>
                <td>{fechaCorta(p.prediccion.egreso_probable)}</td>
                <td>{fechaCorta(p.prediccion.egreso_a_mas_tardar)}</td>
                <td>{(p.prediccion.evolucion || '').replaceAll('_', ' ')}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </section>
  )
}
