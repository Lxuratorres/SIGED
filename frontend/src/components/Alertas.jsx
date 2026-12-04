import { ROLES } from '../App.jsx'
import { fechaCorta } from './MapaCamas.jsx'

export default function Alertas({ alertas }) {
  if (!alertas.length) return <p className="vacio">Sin alertas abiertas. Todas las camas están dentro de sus tiempos máximos.</p>
  return (
    <section className="lista-alertas">
      {alertas.map((a) => (
        <div key={a.id} className="alerta">
          <div><strong>Cama {a.cama}</strong> · {a.estado}</div>
          <p>{a.mensaje}</p>
          <span className="nota">Responsable: {ROLES[a.responsable] || a.responsable} · desde {fechaCorta(a.creada)}</span>
        </div>
      ))}
    </section>
  )
}
