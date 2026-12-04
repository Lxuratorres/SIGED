import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { fechaCorta } from './MapaCamas.jsx'

const TIPOS = { cirugia: 'Cirugía programada', uci: 'Traslado desde UCI', remision: 'Remisión (referencia)' }

export default function Reservas({ usuario, onCambio }) {
  const [reservas, setReservas] = useState([])
  const [nueva, setNueva] = useState({ tipo: 'cirugia', referencia: '', especialidad: '', fecha_requerida: '' })
  const [mensaje, setMensaje] = useState('')

  const cargar = () => api.reservas().then(setReservas).catch(() => {})
  useEffect(() => { cargar() }, [])

  const ejecutar = async (accion) => {
    try { await accion(); setMensaje(''); cargar(); onCambio() } catch (e) { setMensaje(e.message) }
  }
  const puede = ['coordinacion', 'admisiones'].includes(usuario.rol)

  return (
    <section>
      <table className="tabla">
        <thead><tr><th>Tipo</th><th>Referencia</th><th>Especialidad</th><th>Requerida para</th><th>Estado</th><th>Cama</th><th></th></tr></thead>
        <tbody>
          {reservas.map((r) => (
            <tr key={r.id}>
              <td>{TIPOS[r.tipo]}</td><td>{r.referencia}</td><td>{r.especialidad}</td>
              <td>{fechaCorta(r.fecha_requerida)}</td><td>{r.estado}</td><td>{r.cama || '—'}</td>
              <td>{r.estado === 'pendiente' && (
                <button disabled={!puede} onClick={() => ejecutar(() => api.asignarReserva(r.id, usuario))}>Asignar cama</button>
              )}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>Nueva reserva</h3>
      <div className="formulario fila">
        <label>Tipo
          <select value={nueva.tipo} onChange={(e) => setNueva({ ...nueva, tipo: e.target.value })}>
            {Object.entries(TIPOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label>Referencia<input placeholder="CX-2026-0500" value={nueva.referencia} onChange={(e) => setNueva({ ...nueva, referencia: e.target.value })} /></label>
        <label>Especialidad<input value={nueva.especialidad} onChange={(e) => setNueva({ ...nueva, especialidad: e.target.value })} /></label>
        <label>Fecha y hora<input type="datetime-local" value={nueva.fecha_requerida} onChange={(e) => setNueva({ ...nueva, fecha_requerida: e.target.value })} /></label>
        <button className="primario" disabled={!puede || !nueva.referencia || !nueva.fecha_requerida}
          onClick={() => ejecutar(() => api.crearReserva(nueva))}>Crear reserva</button>
      </div>
      {!puede && <p className="nota">Las reservas las gestiona Coordinación o Admisiones.</p>}
      {mensaje && <div className="error">{mensaje}</div>}
    </section>
  )
}
