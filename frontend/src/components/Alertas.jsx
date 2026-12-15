import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import { ROLES } from '../App.jsx'
import { fechaCorta } from './MapaCamas.jsx'
import Llamada, { Causa } from './Llamada.jsx'
import LlamadaReal from './LlamadaReal.jsx'
import Preguntas from './Preguntas.jsx'

export default function Alertas({ alertas, usuario, onCambio }) {
  const [llamando, setLlamando] = useState(null) // alerta por la que se está llamando
  const [causas, setCausas] = useState([])
  const cargarCausas = useCallback(() => api.causasLlamadas().then(setCausas).catch(() => {}), [])
  const [intentos, setIntentos] = useState(null)
  const [celular, setCelular] = useState(null) // últimos 4 dígitos; null: no hay llamada real
  const [real, setReal] = useState(false) // empieza en simulada para no gastar saldo sin querer
  const [errorAjuste, setErrorAjuste] = useState('')
  useEffect(() => { api.ajustesLlamadas().then((r) => { setIntentos(r.intentos); setCelular(r.celular) }).catch(() => {}) }, [])
  const cambiarIntentos = (n) => api.cambiarIntentos(n)
    .then((r) => { setIntentos(r.intentos); setErrorAjuste('') }).catch((e) => setErrorAjuste(e.message))
  useEffect(() => { cargarCausas() }, [cargarCausas])

  return (
    <section className="lista-alertas">
      <Preguntas onRespondida={() => { cargarCausas(); onCambio() }} />
      {alertas.length
        ? <p className="explica">Cada alerta le llega al área responsable en la campana de SIGED y, si lo activa, como aviso en su celular o computador. Si nadie la atiende a tiempo, también le llega a Coordinación.</p>
        : <p className="vacio">Sin alertas abiertas. Todas las camas están dentro de sus tiempos máximos.</p>}
      {usuario.rol === 'coordinacion' && intentos && (
        <div className="ajuste-llamadas">
        {celular && (
          <label>Llamada
            <select value={real ? 'real' : 'simulada'} onChange={(e) => setReal(e.target.value === 'real')}>
              <option value="simulada">Por el navegador</option>
              <option value="real">Al celular •• {celular}</option>
            </select>
          </label>
        )}
        <label>
          Si no contesta, dejarle la pregunta en sus alertas después de
          <select value={intentos} onChange={(e) => cambiarIntentos(Number(e.target.value))}>
            {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} {n === 1 ? 'llamada' : 'llamadas'}</option>)}
          </select>
        </label>
        </div>
      )}
      {errorAjuste && <div className="error">{errorAjuste}</div>}
      {alertas.map((a) => (
        <div key={a.id} className="alerta">
          <div><strong>Cama {a.cama}</strong> · {a.estado}</div>
          <p>{a.mensaje}</p>
          {a.llamada && <Causa llamada={a.llamada} />}
          {a.espera_respuesta && <p className="nota">El encargado no contestó o no podía hablar. La pregunta está en las alertas de su área.</p>}
          <div className="alerta-pie">
            <span className="nota">Responsable: {ROLES[a.responsable] || a.responsable} · desde {fechaCorta(a.creada)}</span>
            {a.escalada && <span className="chip rojo">Escalada a Coordinación</span>}
            <span className={`chip ${a.vista ? '' : 'gris'}`}>{a.vista ? `Vista por ${a.vista_por}` : 'Sin ver'}</span>
            {usuario.rol === 'coordinacion' && (
              <button className="llamar" onClick={() => setLlamando(a)}>{a.llamada ? 'Volver a llamar' : 'Llamar al encargado'}</button>
            )}
          </div>
        </div>
      ))}

      {causas.length > 0 && (
        <div className="causas">
          <h3>Causas más repetidas según las llamadas</h3>
          {causas.map((c) => (
            <div key={c.paso + c.causa} className="causa-fila">
              <strong>{c.veces} {c.veces === 1 ? 'vez' : 'veces'}</strong>
              <div><b>{c.causa}</b> · {c.paso}<p>{c.recomendacion}</p></div>
            </div>
          ))}
        </div>
      )}

      {llamando && real && (
        <LlamadaReal alerta={llamando} onNavegador={() => setReal(false)} onCerrar={() => setLlamando(null)} onRegistrada={() => { cargarCausas(); onCambio() }} />
      )}
      {llamando && !real && (
        <Llamada alerta={llamando} onCerrar={() => setLlamando(null)} onRegistrada={() => { cargarCausas(); onCambio() }} />
      )}
    </section>
  )
}
