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
        {datos.map((d) => (
          <div key={d.horas} className={`tarjeta ${d.balance < 0 ? 'negativa' : 'positiva'}`}>
            <h3>Próximas {d.horas} horas</h3>
            <table>
              <tbody>
                <tr><td>Camas disponibles ahora</td><td>{d.disponibles_ahora}</td></tr>
                <tr><td>Liberaciones esperadas (IA)</td><td>+{d.liberaciones_esperadas}</td></tr>
                <tr><td>Cirugías programadas</td><td>−{d.demanda_por_tipo.cirugia}</td></tr>
                <tr><td>Traslados desde UCI</td><td>−{d.demanda_por_tipo.uci}</td></tr>
                <tr><td>Remisiones</td><td>−{d.demanda_por_tipo.remision}</td></tr>
                <tr className="total"><td>Balance</td><td>{d.balance > 0 ? '+' : ''}{d.balance}</td></tr>
              </tbody>
            </table>
            <p className="nota">
              {d.balance < 0
                ? 'Alerta: la demanda supera las camas esperadas. Acelerar egresos o reprogramar.'
                : 'Hay margen para aceptar remisiones adicionales.'}
            </p>
          </div>
        ))}
      </div>

      <h3>Pacientes con egreso más próximo</h3>
      <table className="tabla">
        <thead><tr><th>Cama</th><th>Paciente</th><th>Diagnóstico</th><th>Egreso probable</th><th>A más tardar</th><th>Evolución</th></tr></thead>
        <tbody>
          {proximos.map((c) => (
            <tr key={c.id}>
              <td>{c.codigo}</td><td>{c.paciente.codigo}</td><td>{c.paciente.grupo_diagnostico}</td>
              <td>{fechaCorta(c.paciente.prediccion.egreso_probable)}</td>
              <td>{fechaCorta(c.paciente.prediccion.egreso_a_mas_tardar)}</td>
              <td>{c.paciente.prediccion.evolucion.replaceAll('_', ' ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
