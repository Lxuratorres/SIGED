import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { fechaCorta } from './MapaCamas.jsx'

const ESTADOS = { pendiente: 'Pendiente', asignada: 'Cama asignada', atendida: 'Atendida' }
const VACIA = {
  tipo: 'cirugia', recurso: 'quirofano_cama', paciente_nombre: '', paciente_documento: '',
  medico: '', especialidad: '', fecha_requerida: '',
}

function ElegirCama({ reserva, camas, onConfirmar, onCancelar }) {
  const libres = camas.filter((c) => c.estado === 'DISPONIBLE')
  const [elegida, setElegida] = useState(libres[0]?.id ?? null)
  if (!libres.length) {
    return (
      <div className="elegir-cama">
        <p className="error">No hay camas disponibles ahora. Revise en Pronóstico cuáles se liberan pronto.</p>
        <button onClick={onCancelar}>Cerrar</button>
      </div>
    )
  }
  const cama = libres.find((c) => c.id === elegida)
  return (
    <div className="elegir-cama">
      <p><b>{libres.length} {libres.length === 1 ? 'cama disponible' : 'camas disponibles'}</b> para {reserva.paciente_nombre}. Elija una:</p>
      <div className="camas-libres">
        {libres.map((c) => (
          <button key={c.id} className={`cama-libre ${elegida === c.id ? 'elegida' : ''}`} onClick={() => setElegida(c.id)}>
            <strong>{c.codigo}</strong>
            <span>{c.area}</span>
          </button>
        ))}
      </div>
      <div className="botones">
        <button className="primario" onClick={() => onConfirmar(elegida)}>Reservar la cama {cama?.codigo}</button>
        <button onClick={onCancelar}>Cancelar</button>
      </div>
    </div>
  )
}

export default function Reservas({ usuario, camas, onCambio }) {
  const [reservas, setReservas] = useState([])
  const [cat, setCat] = useState(null)
  const [nueva, setNueva] = useState(VACIA)
  const [eligiendo, setEligiendo] = useState(null)
  const [mensaje, setMensaje] = useState('')

  const cargar = () => api.reservas().then(setReservas).catch(() => {})
  useEffect(() => { cargar(); api.catalogosReservas().then(setCat).catch(() => {}) }, [])

  const ejecutar = async (accion) => {
    try { await accion(); setMensaje(''); cargar(); onCambio() } catch (e) { setMensaje(e.message) }
  }
  const puede = ['coordinacion', 'admisiones'].includes(usuario.rol)
  const disponibles = camas.filter((c) => c.estado === 'DISPONIBLE').length

  const cambiarTipo = (tipo) => setNueva({ ...nueva, tipo, recurso: tipo === 'cirugia' ? 'quirofano_cama' : 'cama' })
  const cambiarMedico = (medico) => {
    const m = cat?.medicos.find((x) => x.nombre === medico)
    setNueva({ ...nueva, medico, especialidad: m ? m.especialidad : nueva.especialidad })
  }
  const completa = nueva.paciente_nombre.trim().length >= 3 && nueva.paciente_documento.trim().length >= 3
    && nueva.medico.trim().length >= 3 && nueva.fecha_requerida

  return (
    <section className="reservas">
      <p className="explica">
        Reservas de pacientes que van a llegar. Cada una dice qué se reserva (solo la cama, o el quirófano y la cama)
        y quién es el médico responsable. Hay <b>{disponibles} {disponibles === 1 ? 'cama disponible' : 'camas disponibles'}</b> ahora.
      </p>

      <div className="lista-reservas">
        {reservas.map((r) => (
          <article key={r.id} className={`reserva ${r.estado}`}>
            <div className="reserva-datos">
              <div className="reserva-etiquetas">
                <span className={`chip tipo-${r.tipo}`}>{r.tipo_nombre}</span>
                <span className={`chip recurso-${r.recurso}`}>{r.recurso_nombre}</span>
                <span className="nota">Solicitud {r.referencia}</span>
              </div>
              <strong className="reserva-paciente">{r.paciente_nombre || 'Paciente sin nombre'}</strong>
              <span className="nota">{r.paciente_documento}</span>
              <p className="reserva-medico">{r.medico}{r.especialidad ? ` · ${r.especialidad}` : ''}</p>
            </div>
            <div className="reserva-fecha">
              <span className="nota">Requerida para</span>
              <strong>{fechaCorta(r.fecha_requerida)}</strong>
            </div>
            <div className="reserva-accion">
              {r.estado === 'pendiente' ? (
                <button className="primario grande" disabled={!puede} onClick={() => setEligiendo(r.id)}>
                  Asignar cama
                </button>
              ) : (
                <span className="chip verde">{ESTADOS[r.estado]}{r.cama ? ` · ${r.cama}` : ''}</span>
              )}
            </div>
            {eligiendo === r.id && (
              <ElegirCama
                reserva={r}
                camas={camas}
                onCancelar={() => setEligiendo(null)}
                onConfirmar={(cama_id) => ejecutar(async () => {
                  await api.asignarReserva(r.id, { ...usuario, cama_id })
                  setEligiendo(null)
                })}
              />
            )}
          </article>
        ))}
      </div>
      {mensaje && <div className="error">{mensaje}</div>}

      <h3>Nueva reserva</h3>
      <div className="tarjeta-form">
        <div className="formulario reserva-form">
          <label>Tipo
            <select value={nueva.tipo} onChange={(e) => cambiarTipo(e.target.value)}>
              {cat && Object.entries(cat.tipos).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <div className="campo">
            <span>¿Qué se reserva?</span>
            <div className="segmentado">
              {cat && Object.entries(cat.recursos).map(([k, v]) => (
                <button key={k} type="button" className={nueva.recurso === k ? 'activo' : ''}
                  onClick={() => setNueva({ ...nueva, recurso: k })}>{v}</button>
              ))}
            </div>
          </div>
          <label>Nombre del paciente
            <input value={nueva.paciente_nombre} placeholder="Nombre y apellido"
              onChange={(e) => setNueva({ ...nueva, paciente_nombre: e.target.value })} />
          </label>
          <label>Documento o código
            <input value={nueva.paciente_documento} placeholder="CC 1047… o P-0040"
              onChange={(e) => setNueva({ ...nueva, paciente_documento: e.target.value })} />
          </label>
          <label>Médico responsable
            <input list="medicos" value={nueva.medico} placeholder="Elija de la lista o escriba el nombre"
              onChange={(e) => cambiarMedico(e.target.value)} />
            <datalist id="medicos">
              {cat?.medicos.map((m) => <option key={m.nombre} value={m.nombre}>{m.especialidad}</option>)}
            </datalist>
          </label>
          <label>Especialidad
            <input value={nueva.especialidad} onChange={(e) => setNueva({ ...nueva, especialidad: e.target.value })} />
          </label>
          <label>Fecha y hora requerida
            <input type="datetime-local" value={nueva.fecha_requerida}
              onChange={(e) => setNueva({ ...nueva, fecha_requerida: e.target.value })} />
          </label>
        </div>
        <button className="primario" disabled={!puede || !completa}
          onClick={() => ejecutar(async () => { await api.crearReserva(nueva); setNueva(VACIA) })}>
          Crear reserva
        </button>
        {!puede && <p className="nota">Las reservas las gestiona Coordinación o Admisiones.</p>}
        <p className="nota">El número de la solicitud se genera solo. En la demostración los pacientes y médicos son ficticios.</p>
      </div>
    </section>
  )
}
