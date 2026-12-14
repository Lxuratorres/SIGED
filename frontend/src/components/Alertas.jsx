import { ROLES } from '../App.jsx'
import { fechaCorta } from './MapaCamas.jsx'

export default function Alertas({ alertas }) {
  if (!alertas.length) return <p className="vacio">Sin alertas abiertas. Todas las camas están dentro de sus tiempos máximos.</p>
  return (
    <section className="lista-alertas">
      <p className="explica">Cada alerta le llega al área responsable en la campana de SIGED y, si lo activa, como aviso en su celular o computador. Si nadie la atiende a tiempo, también le llega a Coordinación.</p>
      {alertas.map((a) => (
        <div key={a.id} className="alerta">
          <div><strong>Cama {a.cama}</strong> · {a.estado}</div>
          <p>{a.mensaje}</p>
          <div className="alerta-pie">
            <span className="nota">Responsable: {ROLES[a.responsable] || a.responsable} · desde {fechaCorta(a.creada)}</span>
            {a.escalada && <span className="chip rojo">Escalada a Coordinación</span>}
            <span className={`chip ${a.vista ? '' : 'gris'}`}>{a.vista ? `Vista por ${a.vista_por}` : 'Sin ver'}</span>
          </div>
        </div>
      ))}
    </section>
  )
}
