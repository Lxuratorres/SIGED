import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import MapaCamas from './components/MapaCamas.jsx'
import DetalleCama from './components/DetalleCama.jsx'
import Pronostico from './components/Pronostico.jsx'
import Reservas from './components/Reservas.jsx'
import Alertas from './components/Alertas.jsx'
import Indicadores from './components/Indicadores.jsx'

// En el prototipo el usuario elige su rol. En el piloto esto se reemplaza por inicio de sesión.
export const ROLES = {
  coordinacion: 'Coordinación de hospitalización',
  medico: 'Médico',
  enfermeria: 'Enfermería',
  facturacion: 'Facturación',
  servicios_generales: 'Servicios generales',
  mantenimiento: 'Mantenimiento',
  admisiones: 'Admisiones',
}

const PESTANAS = ['Mapa de camas', 'Pronóstico', 'Reservas', 'Alertas', 'Indicadores']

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
        <div>
          <h1>SIGED</h1>
          <span className="subtitulo">Gestión predictiva de camas · Clínica Medihelp (prototipo)</span>
        </div>
        <label className="rol">
          Estoy usando SIGED como:
          <select value={usuario.rol} onChange={(e) => cambiarRol(e.target.value)}>
            {Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
      </header>

      <nav className="pestanas">
        {PESTANAS.map((p) => (
          <button key={p} className={p === pestana ? 'activa' : ''} onClick={() => setPestana(p)}>
            {p}
            {p === 'Alertas' && alertas.length > 0 && <span className="insignia">{alertas.length}</span>}
          </button>
        ))}
      </nav>

      {error && <div className="error">{error}</div>}

      <main>
        {pestana === 'Mapa de camas' && (
          <div className="mapa-y-detalle">
            <MapaCamas camas={camas} seleccion={seleccion} onSeleccionar={setSeleccion} />
            {camaSel && (
              <DetalleCama cama={camaSel} usuario={usuario} onCambio={recargar} onCerrar={() => setSeleccion(null)} />
            )}
          </div>
        )}
        {pestana === 'Pronóstico' && <Pronostico camas={camas} />}
        {pestana === 'Reservas' && <Reservas usuario={usuario} onCambio={recargar} />}
        {pestana === 'Alertas' && <Alertas alertas={alertas} />}
        {pestana === 'Indicadores' && <Indicadores />}
      </main>
    </div>
  )
}
