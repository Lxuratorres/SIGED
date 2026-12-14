import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import Logo from './components/Logo.jsx'
import Recorrido from './components/Recorrido.jsx'
import MapaCamas from './components/MapaCamas.jsx'
import DetalleCama from './components/DetalleCama.jsx'
import Cuellos from './components/Cuellos.jsx'
import Pronostico from './components/Pronostico.jsx'
import Reservas from './components/Reservas.jsx'
import Alertas from './components/Alertas.jsx'
import Indicadores from './components/Indicadores.jsx'
import Notificaciones from './components/Notificaciones.jsx'

// En el prototipo el usuario elige su rol. En el piloto esto se reemplaza por inicio de sesión.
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
const ROLES_ELEGIBLES = Object.entries(ROLES).filter(([k]) => k !== 'sistema')

const PESTANAS = ['Recorrido del paciente', 'Mapa de camas', 'Cuellos de botella', 'Alertas', 'Reservas', 'Pronóstico', 'Indicadores']

export default function App() {
  const [pestana, setPestana] = useState(PESTANAS[0])
  const [usuario, setUsuario] = useState({ usuario: 'demo.coordinacion', rol: 'coordinacion' })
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

  const cambiarRol = (rol) => setUsuario({ usuario: `demo.${rol}`, rol })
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
          <label className="rol">
            <span>Rol</span>
            <select value={usuario.rol} onChange={(e) => cambiarRol(e.target.value)}>
              {ROLES_ELEGIBLES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <Notificaciones usuario={usuario} onVerTodas={() => setPestana('Alertas')} />
        </div>
      </header>

      <nav className="pestanas" aria-label="Secciones">
        {PESTANAS.map((p) => (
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
        {pestana === 'Alertas' && <Alertas alertas={alertas} />}
        {pestana === 'Reservas' && <Reservas usuario={usuario} camas={camas} onCambio={recargar} />}
        {pestana === 'Pronóstico' && <Pronostico camas={camas} />}
        {pestana === 'Indicadores' && <Indicadores />}
      </main>

      <footer className="pie">Prototipo con pacientes ficticios y datos de demostración · Desarrollado por CODNOVA</footer>
    </div>
  )
}
