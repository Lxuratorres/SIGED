import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { ROLES } from '../App.jsx'
import { Causa } from './Llamada.jsx'

const FASES = { en_llamada: 'En llamada', terminada: 'Llamada terminada', pendiente: 'No pudo responder', cancelada: 'Llamada cancelada', error: 'No se pudo llamar' }

/** Llamada telefónica real (Speko). El servidor marca y sigue la conversación; aquí solo se muestra. */
export default function LlamadaReal({ alerta, onCerrar, onRegistrada, onNavegador }) {
  const [llamada, setLlamada] = useState(null)
  const [s, setS] = useState({ fase: 'marcando', intento: 1, intentos: 1, dialogo: [] })
  const ventana = useRef(null)
  const pedida = useRef(false)
  const activa = ['marcando', 'en_llamada'].includes(s.fase)

  useEffect(() => {
    ventana.current.showModal()
    if (pedida.current) return // nunca marcar dos veces por la misma ventana
    pedida.current = true
    api.llamar(alerta.id, true).then(setLlamada).catch((e) => setS((a) => ({ ...a, fase: 'error', error: e.message })))
  }, [alerta.id])

  useEffect(() => {
    if (!llamada || !activa) return undefined
    const t = setInterval(() => api.seguirLlamada(llamada.id).then((n) => {
      setS(n)
      if (['terminada', 'pendiente'].includes(n.fase)) onRegistrada()
    }).catch((e) => { if (e.estado === 404) setS((a) => ({ ...a, fase: 'error', error: e.message })) }), 1000)
    return () => clearInterval(t)
  }, [llamada, activa])

  // Plan B en vivo: corta la llamada al celular, si sigue, y hace la misma pregunta por el navegador
  const alNavegador = () => {
    if (activa && llamada) api.colgarLlamada(llamada.id).catch(() => {})
    onNavegador()
  }

  return (
    <dialog ref={ventana} className="llamada" onClose={onCerrar} aria-label="Llamada al encargado">
      <header className={activa ? 'timbrando' : ''}>
        <span className="chip">Llamada telefónica</span>
        <strong>{llamada?.encargado || ROLES[alerta.responsable]}</strong>
        <span>{ROLES[alerta.responsable]} · Cama {alerta.cama}</span>
        <span role="status">{s.fase === 'marcando' ? `Llamando al celular… intento ${s.intento} de ${s.intentos}` : FASES[s.fase]}</span>
      </header>
      {s.error && <div className="error" role="alert">{s.error}</div>}
      <div className="dialogo">
        {s.dialogo.map((t, i) => (
          <p key={i} className={t.quien === 'siged' ? 'ia' : 'area'}><b>{t.quien === 'siged' ? 'SIGED' : 'Encargado'}</b>{t.texto}</p>
        ))}
      </div>
      {s.fase === 'pendiente' && <p className="nota">La pregunta quedó en las alertas de su área para que responda cuando tenga tiempo.</p>}
      {s.resultado && <Causa llamada={s.resultado} />}
      {s.fase !== 'terminada' && <button className="contestar" onClick={alNavegador}>Continuar por el navegador</button>}
      {activa && llamada && <button className="colgar" onClick={() => api.colgarLlamada(llamada.id).catch(() => {})}>Colgar</button>}
      <button className="colgar" onClick={() => ventana.current.close()}>{activa ? 'Ocultar (la llamada sigue)' : 'Cerrar'}</button>
    </dialog>
  )
}
