import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { ROLES } from '../App.jsx'

const TIMBRE_MS = 8000 // tiempo para contestar antes de contar un intento perdido
const PAUSA_MS = 1500
const VELOCIDAD = 1.2 // 1 es la velocidad normal de la voz
// Frases con las que el encargado avisa que no puede hablar ahora
const NO_PUEDE = /\bno (te |le )?puedo (hablar|atender|contestar|responder)|\b(ahora|ahorita) no puedo|\bestoy (muy )?ocupad|ll[aá]ma(me|r)? (m[aá]s tarde|despu[eé]s|luego)/i
const Reconocedor = window.SpeechRecognition || window.webkitSpeechRecognition

// Voz del navegador: no tiene costo ni sale a internet en la mayoría de equipos
let vozActual // se guarda para que el navegador no la descarte antes de terminar
function decir(texto, alTerminar = () => {}) {
  if (!('speechSynthesis' in window)) { alTerminar(); return }
  const voz = new SpeechSynthesisUtterance(texto)
  vozActual = voz
  voz.lang = 'es-CO'
  voz.rate = VELOCIDAD
  voz.onend = alTerminar
  voz.onerror = (e) => { if (!['canceled', 'interrupted'].includes(e.error)) alTerminar() }
  const voces = window.speechSynthesis.getVoices().filter((v) => v.lang.startsWith('es'))
  voz.voice = voces.find((v) => /^es[-_](CO|MX|US|419)/.test(v.lang)) || voces[0] || null
  window.speechSynthesis.speak(voz)
}
const callar = () => window.speechSynthesis?.cancel()

/** Llamada simulada al encargado del área. No marca a ningún teléfono. */
export default function Llamada({ alerta, onCerrar, onRegistrada }) {
  const [paso, setPaso] = useState('timbrando') // timbrando · hablando · terminada
  const [intento, setIntento] = useState(1)
  const [enPausa, setEnPausa] = useState(false) // entre un intento y el siguiente
  const [llamada, setLlamada] = useState(null)
  const [oido, setOido] = useState('') // lo que se va entendiendo mientras habla
  const [escuchando, setEscuchando] = useState(false)
  const [despedida, setDespedida] = useState('')
  const [resultado, setResultado] = useState(null)
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const ventana = useRef(null)
  const microfono = useRef(null)
  const cerrada = useRef(false)

  useEffect(() => {
    cerrada.current = false
    ventana.current.showModal()
    window.speechSynthesis?.getVoices() // algunos navegadores cargan las voces al pedirlas
    api.llamar(alerta.id).then((ll) => {
      if (cerrada.current) return
      setLlamada(ll)
    }).catch((e) => setError(e.message))
    return () => { cerrada.current = true; callar(); microfono.current?.abort() }
  }, [alerta.id])

  // Si nadie contesta, se llama otra vez hasta completar los intentos y después la pregunta queda en las alertas del área
  useEffect(() => {
    if (!llamada || paso !== 'timbrando') return undefined
    const reloj = setTimeout(() => {
      if (enPausa) { setEnPausa(false); setIntento(intento + 1) }
      else if (intento < llamada.intentos) setEnPausa(true)
      else { setPaso('sin-respuesta'); aPendiente(llamada, false) }
    }, enPausa ? PAUSA_MS : TIMBRE_MS)
    return () => clearTimeout(reloj)
  }, [llamada, paso, intento, enPausa])

  const contestar = () => {
    setPaso('hablando')
    decir(llamada.pregunta, () => { if (!cerrada.current) escuchar(llamada) })
  }

  // Abre el micrófono. Cuando la persona deja de hablar, su respuesta se guarda sola.
  const escuchar = (ll) => {
    if (!Reconocedor) {
      setError('Este navegador no reconoce la voz. Usa Chrome o Edge, o deja la pregunta en las alertas.')
      return
    }
    setError('')
    setOido('')
    const mic = new Reconocedor()
    let texto = ''
    let fallo = ''
    mic.lang = 'es-CO'
    mic.interimResults = true
    mic.onresult = (e) => {
      texto = Array.from(e.results, (r) => r[0].transcript).join(' ').trim()
      setOido(texto)
    }
    mic.onerror = (e) => { fallo = e.error }
    mic.onend = () => {
      if (microfono.current !== mic) return
      microfono.current = null
      setEscuchando(false)
      if (fallo === 'aborted') return
      if (texto.length >= 2) {
        if (NO_PUEDE.test(texto)) aPendiente(ll)
        else responder(ll, texto)
      } else {
        setError(fallo === 'not-allowed' ? 'Permite el uso del micrófono en el navegador.'
          : fallo === 'network' ? 'El reconocimiento de voz necesita internet.'
            : fallo === 'audio-capture' ? 'No se encontró un micrófono.' : 'No se escuchó una respuesta.')
      }
    }
    microfono.current = mic
    setEscuchando(true)
    mic.start()
  }

  const responder = async (ll, texto) => {
    setEnviando(true)
    try {
      const r = await api.responderLlamada(ll.id, texto)
      decir(r.despedida)
      setResultado(r)
      setPaso('terminada')
      onRegistrada()
    } catch (err) { setError(err.message) } finally { setEnviando(false) }
  }

  const aPendiente = async (ll, enLinea = true) => {
    const mic = microfono.current
    microfono.current = null
    mic?.abort()
    setEscuchando(false)
    callar()
    setEnviando(true)
    setError('')
    try {
      const r = await api.dejarPendiente(ll.id)
      if (enLinea) {
        decir(r.despedida)
        setPaso('terminada')
      }
      setDespedida(r.despedida)
      onRegistrada()
    } catch (err) { setError(err.message) } finally { setEnviando(false) }
  }

  return (
    <dialog ref={ventana} className="llamada" onClose={onCerrar} aria-label="Llamada al encargado">
      <header className={paso}>
        <span className="chip">Llamada simulada</span>
        <strong>{llamada?.encargado || ROLES[alerta.responsable]}</strong>
        <span>{llamada?.encargado ? `${ROLES[alerta.responsable]} · ` : ''}Cama {alerta.cama}</span>
        <span role="status">{paso === 'timbrando' ? (enPausa ? 'No contestó. Llamando otra vez…' : `Llamando… intento ${intento} de ${llamada?.intentos || 1}`) : paso === 'sin-respuesta' ? 'No contestó' : paso === 'hablando' ? 'En llamada' : 'Llamada terminada'}</span>
      </header>
      {error && <div className="error" role="alert">{error}</div>}

      {paso === 'timbrando' && llamada && !enPausa && <button className="contestar" onClick={contestar}>Contestar</button>}
      {paso === 'sin-respuesta' && !error && (
        <p className="nota">{despedida ? 'La pregunta quedó en las alertas de su área para que responda cuando tenga tiempo.' : 'Dejando la pregunta en las alertas…'}</p>
      )}

      {['hablando', 'terminada'].includes(paso) && (
        <div className="dialogo">
          <p className="ia"><b>SIGED</b>{llamada.pregunta}</p>
          {resultado && <p className="area"><b>Encargado</b>{resultado.respuesta}</p>}
          {(resultado || despedida) && <p className="ia"><b>SIGED</b>{despedida || resultado.despedida}</p>}
        </div>
      )}

      {paso === 'hablando' && (
        <div className="hablar">
          <p className={escuchando ? 'escuchando' : ''} role="status">
            {escuchando ? oido || 'Escuchando… habla ahora' : enviando ? 'Registrando…' : oido}
          </p>
          <div className="botones">
            {!escuchando && !enviando && Reconocedor && (
              <button onClick={() => { callar(); escuchar(llamada) }}>Hablar</button>
            )}
            <button disabled={enviando} onClick={() => aPendiente(llamada)}>No puedo hablar ahora</button>
          </div>
        </div>
      )}

      {resultado && <Causa llamada={resultado} />}
      <button className="colgar" onClick={() => ventana.current.close()}>{['terminada', 'sin-respuesta'].includes(paso) ? 'Cerrar' : 'Colgar'}</button>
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
