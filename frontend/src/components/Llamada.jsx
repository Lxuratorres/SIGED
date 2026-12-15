import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { ROLES } from '../App.jsx'

const TIMBRE_MS = 2500
const EJEMPLOS = ['Falta la autorización de la EPS', 'El médico no ha firmado la epicrisis', 'Estoy sola en el turno', 'La familia no ha llegado']

// Voz del navegador: no tiene costo ni sale a internet en la mayoría de equipos
function decir(texto) {
  if (!('speechSynthesis' in window)) return
  const voz = new SpeechSynthesisUtterance(texto)
  voz.lang = 'es-CO'
  const voces = window.speechSynthesis.getVoices().filter((v) => v.lang.startsWith('es'))
  voz.voice = voces.find((v) => /^es[-_](CO|MX|US|419)/.test(v.lang)) || voces[0] || null
  window.speechSynthesis.speak(voz)
}
const callar = () => window.speechSynthesis?.cancel()

/** Llamada simulada al encargado del área. No marca a ningún teléfono. */
export default function Llamada({ alerta, onCerrar, onRegistrada }) {
  const [paso, setPaso] = useState('timbrando') // timbrando · hablando · terminada
  const [llamada, setLlamada] = useState(null)
  const [respuesta, setRespuesta] = useState('')
  const [resultado, setResultado] = useState(null)
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const ventana = useRef(null)

  useEffect(() => {
    let cerrada = false
    let reloj
    ventana.current.showModal()
    window.speechSynthesis?.getVoices() // algunos navegadores cargan las voces al pedirlas
    api.llamar(alerta.id).then((ll) => {
      if (cerrada) return
      setLlamada(ll)
      reloj = setTimeout(() => { setPaso('hablando'); decir(ll.pregunta) }, TIMBRE_MS)
    }).catch((e) => setError(e.message))
    return () => { cerrada = true; clearTimeout(reloj); callar() }
  }, [alerta.id])

  const responder = async (e) => {
    e.preventDefault()
    setEnviando(true)
    setError('')
    try {
      const r = await api.responderLlamada(llamada.id, respuesta)
      callar()
      decir(r.despedida)
      setResultado(r)
      setPaso('terminada')
      onRegistrada()
    } catch (err) { setError(err.message) } finally { setEnviando(false) }
  }

  return (
    <dialog ref={ventana} className="llamada" onClose={onCerrar} aria-label="Llamada al encargado">
      <header className={paso}>
        <span className="chip">Llamada simulada</span>
        <strong>{llamada?.encargado || ROLES[alerta.responsable]}</strong>
        <span>{llamada?.encargado ? `${ROLES[alerta.responsable]} · ` : ''}Cama {alerta.cama}</span>
        <span role="status">{paso === 'timbrando' ? 'Llamando…' : paso === 'hablando' ? 'En llamada' : 'Llamada terminada'}</span>
      </header>
      {error && <div className="error" role="alert">{error}</div>}

      {paso !== 'timbrando' && (
        <div className="dialogo">
          <p className="ia"><b>SIGED</b>{llamada.pregunta}</p>
          {resultado && <p className="area"><b>Encargado</b>{resultado.respuesta}</p>}
          {resultado && <p className="ia"><b>SIGED</b>{resultado.despedida}</p>}
        </div>
      )}

      {paso === 'hablando' && (
        <form onSubmit={responder}>
          <label className="campo">Respuesta del encargado
            <textarea rows={2} value={respuesta} onChange={(e) => setRespuesta(e.target.value)} maxLength={1000} autoFocus />
          </label>
          <div className="botones">
            {EJEMPLOS.map((t) => <button type="button" key={t} onClick={() => setRespuesta(t)}>{t}</button>)}
          </div>
          <button className="primario" disabled={enviando || respuesta.trim().length < 2}>Responder</button>
        </form>
      )}

      {resultado && <Causa llamada={resultado} />}
      <button className="colgar" onClick={() => ventana.current.close()}>{paso === 'terminada' ? 'Cerrar' : 'Colgar'}</button>
    </dialog>
  )
}

export function Causa({ llamada }) {
  return (
    <div className="causa">
      <span><b>Causa:</b> {llamada.causa}</span>
      <span><b>Recomendación:</b> {llamada.recomendacion}</span>
    </div>
  )
}
