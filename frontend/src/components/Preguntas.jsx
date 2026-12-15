import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import { hora } from './Recorrido.jsx'

/** Preguntas de las llamadas que el área no pudo atender. Responde aquí cuando tenga tiempo. */
export default function Preguntas({ onRespondida }) {
  const [lista, setLista] = useState([])
  const [textos, setTextos] = useState({})
  const [gracias, setGracias] = useState('')
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const cargar = useCallback(() => api.preguntas().then(setLista).catch(() => {}), [])
  useEffect(() => {
    cargar()
    const t = setInterval(cargar, 4000)
    return () => clearInterval(t)
  }, [cargar])

  const responder = async (e, p) => {
    e.preventDefault()
    setEnviando(true)
    setError('')
    try {
      await api.responderPregunta(p.id, textos[p.id])
      setGracias(`Gracias, quedó registrado lo de la cama ${p.cama}.`)
      onRespondida()
    } catch (err) { setError(err.message) } finally { setEnviando(false); cargar() }
  }

  return (
    <>
      {gracias && <div className="gracias" role="status">{gracias}</div>}
      {error && <div className="error" role="alert">{error}</div>}
      {lista.map((p) => (
        <form key={p.id} className="pregunta" onSubmit={(e) => responder(e, p)}>
          <strong>Cama {p.cama}: ¿qué está pasando?</strong>
          <span className="nota">Te llamamos a las {hora(p.creada)}. La cama está en {p.estado} y falta {p.tarea}.</span>
          <textarea rows={2} maxLength={1000} aria-label={`Respuesta sobre la cama ${p.cama}`} placeholder="Cuéntanos la causa del atraso"
            value={textos[p.id] || ''} onChange={(e) => setTextos({ ...textos, [p.id]: e.target.value })} />
          <button className="primario" disabled={enviando || (textos[p.id] || '').trim().length < 2}>Responder</button>
        </form>
      ))}
    </>
  )
}
