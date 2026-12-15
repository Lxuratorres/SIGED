import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { duracion } from '../tiempo.js'
import CodigoQR from './CodigoQR.jsx'

const FILTROS = [['', 'Todas las rutas'], ['hospitalizacion', 'Hospitalización'], ['cirugia_ambulatoria', 'Cirugía ambulatoria']]
const ETIQUETA_FUENTE = { rfid: 'RFID', ble: 'BLE', hl7: 'HIS', fhir: 'HIS', nfc: 'Manilla', qr: 'QR', camara: 'Cámara', manual: 'Manual' }

// Fecha y hora local en el formato de HL7 v2 (AAAAMMDDHHMMSS)
function marcaLocal() {
  const d = new Date()
  const dos = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}${dos(d.getMonth() + 1)}${dos(d.getDate())}${dos(d.getHours())}${dos(d.getMinutes())}${dos(d.getSeconds())}`
}

export function hora(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleTimeString('es-CO', { hour: '2-digit', minute: '2-digit' })
}

export { duracion } from '../tiempo.js'

function Paso({ p }) {
  return (
    <li className={`paso ${p.estado} ${p.fuera_de_tiempo ? 'tarde' : ''}`}>
      <span className="bola">{p.estado === 'hecho' ? '✓' : ''}</span>
      <strong>{p.nombre}</strong>
      {p.fecha ? (
        <>
          <span className="cuando">
            {hora(p.fecha)}{' '}
            <i className={`fuente ${p.fuente}`} title={`${p.fuente_nombre}${p.lector ? ` · ${p.lector}` : ''}`}>
              {ETIQUETA_FUENTE[p.fuente] || p.fuente}
            </i>
          </span>
          {p.minutos != null && (
            <span className="tiempo">
              {p.estado === 'actual' ? 'lleva ' : ''}
              {duracion(p.minutos)}
              {p.maximo ? ` / máx. ${duracion(p.maximo)}` : ''}
            </span>
          )}
        </>
      ) : (
        <span className="cuando pendiente">pendiente</span>
      )}
    </li>
  )
}

function Entradas({ recorridos, onHecho }) {
  const activos = recorridos.filter((r) => !r.terminado)
  const [config, setConfig] = useState(null)
  const [tag, setTag] = useState('')
  const [lector, setLector] = useState('BLE-PREQX-01')
  const [mensaje, setMensaje] = useState('')
  const [respuesta, setRespuesta] = useState('')

  useEffect(() => { api.configRecorrido().then(setConfig).catch(() => {}) }, [])
  const codigo = tag || activos[0]?.paciente.codigo || 'P-0001'
  const ejemplo = (tipo, ubicacion = '') => [
    `MSH|^~\\&|HOSVITAL|MEDIHELP|SIGED|MEDIHELP|${marcaLocal()}||${tipo}|MSG${Date.now() % 100000}|P|2.5`,
    `PID|1||${codigo}^^^MEDIHELP`,
    `PV1|1|O|${ubicacion}`,
  ].join('\n')

  const enviar = async (accion) => {
    try {
      const r = await accion()
      setRespuesta(r.ack ? `Aceptado: ${r.paciente} → ${r.nombre}\n${r.ack.replace('\r', '\n')}` : `Lectura registrada: ${r.paciente.codigo} → ${r.punto_actual || 'Salida'}`)
      onHecho()
    } catch (e) { setRespuesta(`Rechazado: ${e.message}`) }
  }

  return (
    <details className="entradas">
      <summary>Probar las entradas automáticas (antenas y mensajes del HIS)</summary>
      <div className="dos">
        <div>
          <h4>Lectura de una antena o baliza</h4>
          <div className="formulario">
            <label>Manilla del paciente
              <select value={codigo} onChange={(e) => setTag(e.target.value)}>
                {activos.map((r) => <option key={r.paciente.id}>{r.paciente.codigo}</option>)}
              </select>
            </label>
            <label>Lector
              <select value={lector} onChange={(e) => setLector(e.target.value)}>
                {config && Object.entries(config.lectores).map(([k, v]) => (
                  <option key={k} value={k}>{k} · {config.puntos[v.punto]}</option>
                ))}
              </select>
            </label>
          </div>
          <button className="primario" onClick={() => enviar(() => api.lectura({ tag: codigo, lector }))}>
            Enviar lectura
          </button>
        </div>
        <div>
          <h4>Mensaje HL7 v2 del HIS</h4>
          <div className="botones">
            {[['ADT^A04', '', 'Admisión'], ['ADT^A02', 'QX', 'Traslado a cirugía'], ['ADT^A16', '', 'Alta médica'], ['DFT^P03', '', 'Facturación'], ['ADT^A03', '', 'Egreso']].map(([t, u, n]) => (
              <button key={t + u} onClick={() => setMensaje(ejemplo(t, u))}>{n}</button>
            ))}
          </div>
          <textarea rows={4} value={mensaje} onChange={(e) => setMensaje(e.target.value)} placeholder="Elija un mensaje de ejemplo o pegue uno" />
          <button className="primario" disabled={!mensaje} onClick={() => enviar(() => api.hl7(mensaje))}>
            Enviar mensaje
          </button>
        </div>
      </div>
      {respuesta && <pre className="respuesta">{respuesta}</pre>}
      <p className="nota">En el prototipo las antenas y el HIS se simulan. En el piloto, estas mismas entradas las envían las antenas RFID/BLE y el HIS de la clínica.</p>
    </details>
  )
}

export default function Recorrido({ onCambio }) {
  const [ruta, setRuta] = useState('')
  const [recorridos, setRecorridos] = useState(null)
  const [auto, setAuto] = useState(false)
  const [aviso, setAviso] = useState('')
  const [verQr, setVerQr] = useState(null) // paciente cuyo QR está abierto
  const [escaneado, setEscaneado] = useState(null) // última manilla leída: { id, fecha }
  const vistos = useRef(null) // último registro conocido de cada paciente

  const cargar = useCallback(() => api.recorridos().then((todos) => {
    // Si el escáner registró algo desde la consulta anterior, ese paciente sube al primer lugar
    const nuevos = todos.filter((r) => vistos.current && ['nfc', 'qr', 'camara'].includes(r.ultima_fuente)
      && vistos.current.get(r.paciente.id) !== r.ultimo_registro)
    if (nuevos.length) {
      const r = nuevos.reduce((a, b) => (b.ultimo_registro > a.ultimo_registro ? b : a))
      setEscaneado({ id: r.paciente.id, registro: r.ultimo_registro })
    }
    vistos.current = new Map(todos.map((r) => [r.paciente.id, r.ultimo_registro]))
    setRecorridos(todos)
  }).catch(() => {}), [])
  useEffect(() => {
    cargar()
    const t = setInterval(cargar, 1000) // el tablero refleja cada escaneo en cerca de un segundo
    return () => clearInterval(t)
  }, [cargar])

  const ejecutar = useCallback(async (accion) => {
    try { await accion(); setAviso(''); cargar(); onCambio() } catch (e) { setAviso(e.message) }
  }, [cargar, onCambio])

  useEffect(() => {
    if (!auto) return undefined
    const t = setInterval(() => ejecutar(() => api.simularSiguiente()), 3500)
    return () => clearInterval(t)
  }, [auto, ejecutar])

  if (!recorridos) return <p className="vacio">Cargando recorridos…</p>
  const deRuta = recorridos.filter((r) => !ruta || r.paciente.ruta === ruta)
  const leido = recorridos.find((r) => r.paciente.id === escaneado?.id)
  const lista = leido ? [leido, ...deRuta.filter((r) => r !== leido)] : deRuta
  const activos = deRuta.filter((r) => !r.terminado)
  const tarde = activos.filter((r) => r.fuera_de_tiempo).length
  const registros = deRuta.flatMap((r) => r.pasos.filter((p) => p.fecha))
  const automaticos = registros.length ? Math.round(100 * registros.filter((p) => p.fuente !== 'manual').length / registros.length) : 0

  return (
    <section>
      <div className="kpis">
        <div className="kpi"><strong>{activos.length}</strong><span>Pacientes en la clínica</span></div>
        <div className={`kpi ${tarde ? 'malo' : ''}`}><strong>{tarde}</strong><span>Fuera del tiempo máximo</span></div>
        <div className="kpi"><strong>{automaticos}%</strong><span>Registros automáticos (manillas, antenas e HIS)</span></div>
      </div>

      <div className="barra">
        <div className="filtros">
          {FILTROS.map(([v, t]) => (
            <button key={v} className={ruta === v ? 'activa' : ''} onClick={() => setRuta(v)}>{t}</button>
          ))}
        </div>
        <div className="acciones">
          <a className="abrir-escaner" href="#escaner">Abrir escáner</a>
          <button onClick={() => ejecutar(() => api.simularLlegada())}>+ Llegada a portería</button>
          <button onClick={() => ejecutar(() => api.simularSiguiente())}>Siguiente lectura</button>
          <label className="interruptor">
            <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
            Simulación automática
          </label>
        </div>
      </div>
      {aviso && <div className="error">{aviso}</div>}

      <div className="recorridos">
        {lista.map((r) => {
          const pac = r.paciente
          const nombreMostrar = pac.nombre || pac.codigo
          return (
            <article key={r === leido ? `${pac.id}-${escaneado.registro}` : pac.id} className={`recorrido ${r === leido ? 'escaneado' : ''} ${r.terminado ? 'terminado' : ''} ${r.fuera_de_tiempo ? 'tarde' : ''}`}>
              <header>
                <div>
                  <strong className="codigo">{nombreMostrar}</strong>
                  <span className="meta-paciente">
                    {pac.codigo}
                    {pac.edad != null && ` · ${pac.edad} años`}
                    {pac.sexo && ` · ${pac.sexo === 'F' ? 'Mujer' : 'Hombre'}`}
                  </span>
                  <span className={`ruta ${pac.ruta}`}>{pac.ruta_nombre}</span>
                  {r === leido && <span className="chip verde">Recién escaneado</span>}
                  {pac.cama && <span className="chip">Cama {pac.cama}</span>}
                </div>
                <div className="donde">
                  {r.terminado ? (
                    <span className="chip gris">Salió de la clínica</span>
                  ) : (
                    <>
                      <span>
                        Ahora en <b>{r.punto_actual}</b>
                        {r.minutos_en_punto != null && ` · lleva ${duracion(r.minutos_en_punto)}`}
                        {r.maximo ? ` (máx. ${duracion(r.maximo)})` : ''}
                      </span>
                      {r.fuera_de_tiempo && <span className="chip rojo">Fuera de tiempo</span>}
                      <button className="mini" onClick={() => setVerQr(pac)}>Ver QR</button>
                      <button className="mini" onClick={() => ejecutar(() => api.simularSiguiente(pac.id))}>
                        Simular siguiente lectura
                      </button>
                    </>
                  )}
                </div>
              </header>
              <ol className="pasos">{r.pasos.map((p) => <Paso key={p.punto} p={p} />)}</ol>
            </article>
          )
        })}
      </div>

      {verQr && <CodigoQR paciente={verQr} onCerrar={() => setVerQr(null)} />}

      <Entradas recorridos={recorridos} onHecho={() => { cargar(); onCambio() }} />
    </section>
  )
}
