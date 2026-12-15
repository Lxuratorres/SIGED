import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import Logo from './components/Logo.jsx'
import Login from './components/Login.jsx'
import Recorrido from './components/Recorrido.jsx'
import MapaCamas from './components/MapaCamas.jsx'
import DetalleCama from './components/DetalleCama.jsx'
import Cuellos from './components/Cuellos.jsx'
import Pronostico from './components/Pronostico.jsx'
import Reservas from './components/Reservas.jsx'
import Alertas from './components/Alertas.jsx'
import Indicadores from './components/Indicadores.jsx'
import Escaner from './components/Escaner.jsx'
import Notificaciones from './components/Notificaciones.jsx'

// El rol llega con la sesión (ver Login.jsx y backend/app/auth.py)
export const ROLES = {
  coordinacion: 'Coordinación de hospitalización',
  medico: 'Médico',
  enfermeria: 'Enfermería',
  facturacion: 'Facturación',
  servicios_generales: 'Servicios generales',
  mantenimiento: 'Mantenimiento',
  admisiones: 'Admisiones',
  sistema: 'Registro automático',
}

const VISTAS_POR_ROL = {
  medico:               ['Recorrido del paciente', 'Mapa de camas', 'Alertas'],
  enfermeria:           ['Recorrido del paciente', 'Mapa de camas', 'Alertas'],
  mantenimiento:        ['Mapa de camas', 'Alertas'],
  servicios_generales:  ['Mapa de camas', 'Alertas'],
  facturacion:          ['Recorrido del paciente', 'Mapa de camas', 'Alertas', 'Pronóstico'],
  admisiones:           ['Recorrido del paciente', 'Mapa de camas', 'Alertas', 'Reservas'],
  coordinacion:         ['Recorrido del paciente', 'Mapa de camas', 'Cuellos de botella',
                         'Alertas', 'Reservas', 'Pronóstico', 'Indicadores'],
}

const PESTANAS = ['Recorrido del paciente', 'Mapa de camas', 'Cuellos de botella', 'Alertas', 'Reservas', 'Pronóstico', 'Indicadores']

export default function App() {
  const [usuario, setUsuario] = useState(undefined) // undefined: comprobando · null: sin sesión
  const [aviso, setAviso] = useState('')
  const [enEscaner, setEnEscaner] = useState(window.location.hash === '#escaner')
  const conSesion = useRef(false)
  conSesion.current = !!usuario

  useEffect(() => {
    api.yo().then(setUsuario).catch(() => setUsuario(null))
    // Se confirma con el servidor: el rechazo puede ser de una consulta que iba en camino al cerrar sesión
    const vencida = () => api.yo().catch((e) => {
      if (e.estado !== 401 || !conSesion.current) return
      setAviso('Tu sesión terminó. Vuelve a entrar para continuar.')
      setUsuario(null)
    })
    window.addEventListener('siged:sesion-vencida', vencida)
    return () => window.removeEventListener('siged:sesion-vencida', vencida)
  }, [])

  // El escáner tiene su propia dirección (/#escaner) para abrirlo directo en el celular
  useEffect(() => {
    const cambio = () => setEnEscaner(window.location.hash === '#escaner')
    window.addEventListener('hashchange', cambio)
    return () => window.removeEventListener('hashchange', cambio)
  }, [])

  if (usuario === undefined) return null
  if (!usuario) return <Login aviso={aviso} onEntrar={(u) => { setAviso(''); setUsuario(u) }} />
  if (enEscaner) return <Escaner />
  return <Tablero usuario={usuario} onSalir={() => setUsuario(null)} />
}

function Tablero({ usuario, onSalir }) {
  const pestanasVisibles = VISTAS_POR_ROL[usuario.rol] || PESTANAS
  const [pestana, setPestana] = useState(pestanasVisibles[0])
  const [camas, setCamas] = useState([])
  const [alertas, setAlertas] = useState([])
  const [seleccion, setSeleccion] = useState(null)
  const [error, setError] = useState('')

  const recargar = useCallback(async () => {
    try {
      const [c, a] = await Promise.all([api.camas(), api.alertas()])
      setCamas(c)
      setAlertas(a)
      setError('')
    } catch (e) {
      setError('No hay conexión con el servidor de SIGED (¿está corriendo el backend?)')
    }
  }, [])

  useEffect(() => {
    recargar()
    const t = setInterval(recargar, 5000)
    return () => clearInterval(t)
  }, [recargar])

  const salir = async () => {
    try {
      await api.salir()
      onSalir()
    } catch {
      setError('No se pudo cerrar la sesión. Intenta de nuevo.')
    }
  }
  const camaSel = camas.find((c) => c.id === seleccion)

  return (
    <div className="app">
      <header className="cabecera">
        <div className="marca">
          <Logo size={40} />
          <div>
            <h1>SIGED</h1>
            <span className="subtitulo">Trazabilidad del paciente y gestión de camas</span>
          </div>
        </div>
        <div className="cabecera-der">
          <div className="cuenta" title={usuario.usuario}>
            <strong>{usuario.nombre}</strong>
            <span>{ROLES[usuario.rol]}</span>
          </div>
          <Notificaciones usuario={usuario} onVerTodas={() => setPestana('Alertas')} />
          <button className="salir" onClick={salir}>Cerrar sesión</button>
        </div>
      </header>

      <nav className="pestanas" aria-label="Secciones">
        {pestanasVisibles.map((p) => (
          <button key={p} className={p === pestana ? 'activa' : ''} onClick={() => setPestana(p)}>
            {p}
            {p === 'Alertas' && alertas.length > 0 && <span className="insignia">{alertas.length}</span>}
          </button>
        ))}
      </nav>

      <div className="titulo-seccion">
        <h2>{pestana}</h2>
        <span className="nota">Clínica Medihelp · prototipo con datos de demostración</span>
      </div>

      {error && <div className="error">{error}</div>}

      <main>
        {pestana === 'Recorrido del paciente' && <Recorrido onCambio={recargar} />}
        {pestana === 'Mapa de camas' && (
          <div className="mapa-y-detalle">
            <MapaCamas camas={camas} seleccion={seleccion} onSeleccionar={setSeleccion} />
            {camaSel && (
              <DetalleCama cama={camaSel} usuario={usuario} onCambio={recargar} onCerrar={() => setSeleccion(null)} />
            )}
          </div>
        )}
        {pestana === 'Cuellos de botella' && <Cuellos />}
        {pestana === 'Alertas' && <Alertas alertas={alertas} usuario={usuario} onCambio={recargar} />}
        {pestana === 'Reservas' && <Reservas usuario={usuario} camas={camas} onCambio={recargar} />}
        {pestana === 'Pronóstico' && <Pronostico camas={camas} />}
        {pestana === 'Indicadores' && <Indicadores />}
      </main>

      <footer className="pie">Prototipo con pacientes ficticios y datos de demostración · Desarrollado por CODNOVA</footer>
    </div>
  )
}
