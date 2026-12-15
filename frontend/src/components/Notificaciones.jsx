import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { hora } from './Recorrido.jsx'

// Centro de notificaciones propio de SIGED.
// Cada área recibe solo sus alertas; Coordinación recibe además las que nadie atendió a tiempo.
// Los avisos del dispositivo nunca llevan datos del paciente: solo la cama y la tarea pendiente.

const soporta = typeof window !== 'undefined' && 'Notification' in window

async function avisoDispositivo(titulo, cuerpo) {
  if (!soporta || Notification.permission !== 'granted') return
  const opciones = { body: cuerpo, icon: '/siged.svg', badge: '/siged.svg', tag: titulo }
  const reg = 'serviceWorker' in navigator ? await navigator.serviceWorker.getRegistration() : null
  if (reg) reg.showNotification(titulo, opciones)
  else new Notification(titulo, opciones)
}

function Campana() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8" />
      <path d="M10.3 20a1.9 1.9 0 0 0 3.4 0" />
    </svg>
  )
}

export default function Notificaciones({ usuario, onVerTodas }) {
  const [lista, setLista] = useState([])
  const [abierto, setAbierto] = useState(false)
  const [permiso, setPermiso] = useState(soporta ? Notification.permission : 'no')
  const conocidas = useRef(null)
  const preguntasConocidas = useRef(null)
  const [preguntas, setPreguntas] = useState([])
  const caja = useRef(null)

  const cargar = useCallback(async () => {
    try {
      const [datos, pend] = await Promise.all([api.notificaciones(), api.preguntas()])
      if (preguntasConocidas.current) {
        pend.filter((p) => !preguntasConocidas.current.has(p.id)).forEach((p) => avisoDispositivo(`SIGED · Cama ${p.cama}`, '¿Qué está pasando? Responde en Alertas'))
      }
      preguntasConocidas.current = new Set(pend.map((p) => p.id))
      setPreguntas(pend)
      if (conocidas.current) {
        datos.filter((n) => !conocidas.current.has(n.id)).forEach((n) => {
          avisoDispositivo(`SIGED · Cama ${n.cama}`, n.escalada ? `Sin atender: ${n.estado}` : `Pendiente: ${n.estado}`)
        })
      }
      conocidas.current = new Set(datos.map((n) => n.id))
      setLista(datos)
    } catch { /* sin conexión: el aviso general lo muestra App */ }
  }, [usuario.rol])

  useEffect(() => {
    conocidas.current = null // al cambiar de rol no se avisa lo que ya estaba abierto
    cargar()
    const t = setInterval(cargar, 5000)
    return () => clearInterval(t)
  }, [cargar])

  useEffect(() => {
    const cerrar = (e) => { if (caja.current && !caja.current.contains(e.target)) setAbierto(false) }
    document.addEventListener('mousedown', cerrar)
    return () => document.removeEventListener('mousedown', cerrar)
  }, [])

  const activar = async () => setPermiso(await Notification.requestPermission())
  const marcarVista = async (n) => {
    if (!n.vista) { await api.alertaVista(n.id).catch(() => {}); cargar() }
  }
  const sinVer = lista.filter((n) => !n.vista).length + preguntas.length

  return (
    <div className="notificaciones" ref={caja}>
      <button className="campana" onClick={() => setAbierto(!abierto)} aria-label={`Notificaciones: ${sinVer} sin ver`}>
        <Campana />
        {sinVer > 0 && <span className="insignia">{sinVer}</span>}
      </button>
      {abierto && (
        <div className="panel-notificaciones" role="dialog" aria-label="Notificaciones">
          <header>
            <strong>Notificaciones</strong>
            <span className="nota">{lista.length ? `${lista.length} pendientes de tu área` : 'Al día'}</span>
          </header>
          {soporta && permiso === 'default' && (
            <button className="activar-avisos" onClick={activar}>Activar avisos en este dispositivo</button>
          )}
          {permiso === 'denied' && <p className="nota">Los avisos están bloqueados en este navegador. Las alertas igual aparecen aquí.</p>}
          {preguntas.map((p) => (
            <button key={p.id} className="pregunta-aviso" onClick={() => { setAbierto(false); onVerTodas() }}>
              <b>Cama {p.cama}: ¿qué está pasando?</b><span>Te llamamos. Toca para responder.</span>
            </button>
          ))}
          {lista.length === 0 ? <p className="nota vacio-mini">No hay tareas fuera de tiempo para tu área.</p> : (
            <ul>
              {lista.map((n) => (
                <li key={n.id} className={n.vista ? '' : 'nueva'}>
                  <button onClick={() => marcarVista(n)}>
                    <span className="n-titulo">Cama {n.cama} · {n.estado}</span>
                    <span className="n-texto">{n.mensaje.replace(/^SIGED - /, '')}</span>
                    <span className="n-meta">
                      {hora(n.creada)}
                      {n.escalada && <em className="chip rojo">Escalada</em>}
                      {n.vista ? <em>Vista por {n.vista_por}</em> : <em>Toca para marcar como vista</em>}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <button className="ver-todas" onClick={() => { setAbierto(false); onVerTodas() }}>Ver todas las alertas</button>
        </div>
      )}
    </div>
  )
}
