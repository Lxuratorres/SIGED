import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { hora } from './Recorrido.jsx'
import CamaraQR from './CamaraQR.jsx'

// Escáner de manillas para el celular. No se elige la ubicación: cada lectura lleva al paciente
// al siguiente punto de su ruta. La lectura puede venir del botón (simulación), de una tarjeta
// RFID/NFC acercada al teléfono o del QR del paciente; todas llegan al mismo POST /api/lecturas.

const LUGAR = {
  PORTERIA: 'Portería', ADMISION: 'Admisión', PREQUIRURGICO: 'Prequirúrgico', QUIROFANO: 'Quirófano',
  RECUPERACION: 'Recuperación', HABITACION: 'Habitación', ALTA_MEDICA: 'Alta médica',
  FACTURACION: 'Facturación', SALIDA: 'Salida',
}
const NUEVA = 'nueva'
const PAUSA_MS = 2100 // un poco más que ESPERA_RELECTURA_SEG del servidor

// Web NFC solo existe en Chrome para Android y solo en páginas HTTPS
function motivoSinNfc() {
  if ('NDEFReader' in window) return ''
  if (!window.isSecureContext) return 'Para leer tarjetas, abre esta página con una dirección https://'
  return 'Este navegador no lee tarjetas NFC. Usa Chrome en un celular Android con NFC.'
}

const tarjetaSimulada = () => `SIM-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`.toUpperCase()

export default function Escaner() {
  const [pacientes, setPacientes] = useState([])
  const [manilla, setManilla] = useState(NUEVA) // código del paciente elegido, o NUEVA
  const [codigo, setCodigo] = useState('')
  const [ruta, setRuta] = useState('cirugia_ambulatoria')
  const [modo, setModo] = useState('boton') // boton · nfc · qr
  const [camara, setCamara] = useState('') // punto de la cámara fija; vacío: sigue la ruta del paciente
  const [ocupado, setOcupado] = useState(false)
  const [mensaje, setMensaje] = useState(null) // { tipo: 'bien' | 'igual' | 'mal', texto, detalle }
  const [actual, setActual] = useState(null) // recorrido del último paciente escaneado
  const enviando = useRef(false)
  const lectorNfc = useRef(null)

  const cargar = useCallback(() => api.recorridos()
    .then((r) => setPacientes(r.filter((x) => !x.terminado))).catch(() => {}), [])
  useEffect(() => {
    cargar()
    const t = setInterval(cargar, 4000)
    return () => clearInterval(t)
  }, [cargar])
  useEffect(() => () => lectorNfc.current?.abort(), [])

  const escanear = async (tag) => {
    if (enviando.current) return
    enviando.current = true
    setOcupado(true)
    try {
      const r = await api.lectura(modo !== 'qr' ? { tag, ruta } : camara ? { tag, lector: `CAM-${camara}` } : { tag, medio: 'qr' })
      const { codigo: cod, nombre } = r.paciente
      const lugar = LUGAR[r.registro.punto]
      if (r.registro.repetida) {
        setMensaje({ tipo: 'igual', texto: `${cod} ya quedó en ${lugar}`, detalle: camara && modo === 'qr' ? 'La cámara lo vio, pero no hay un paso nuevo.' : 'Espera un momento antes de volver a escanear.' })
      } else {
        navigator.vibrate?.(200)
        setMensaje({ tipo: 'bien', texto: `Paciente ${cod} registrado en ${lugar}`, detalle: `${nombre} · ${hora(r.ultima_lectura)}` })
      }
      setActual(r)
      setManilla(r.terminado ? NUEVA : cod)
      setCodigo('')
      cargar()
    } catch (e) {
      navigator.vibrate?.([80, 60, 80])
      setMensaje({ tipo: 'mal', texto: e.estado ? e.message : 'Sin conexión con SIGED', detalle: 'No se registró ningún paso.' })
    } finally {
      setTimeout(() => { enviando.current = false; setOcupado(false) }, PAUSA_MS)
    }
  }
  const alLeer = useRef(escanear)
  alLeer.current = escanear

  const sinNfc = (nuevo) => {
    lectorNfc.current?.abort()
    lectorNfc.current = null
    setMensaje(null)
    setModo(nuevo)
  }

  const conNfc = async () => {
    if (modo === 'nfc') return
    const motivo = motivoSinNfc()
    if (motivo) {
      setMensaje({ tipo: 'mal', texto: 'NFC no disponible aquí', detalle: motivo })
      return
    }
    const control = new AbortController()
    try {
      const lector = new window.NDEFReader()
      lector.addEventListener('reading', ({ serialNumber }) => {
        if (serialNumber) alLeer.current(serialNumber)
        else setMensaje({ tipo: 'mal', texto: 'La tarjeta no entregó su número', detalle: 'Prueba con otra tarjeta.' })
      }, { signal: control.signal })
      lector.addEventListener('readingerror', () => setMensaje({
        tipo: 'mal', texto: 'No se pudo leer la tarjeta',
        detalle: 'Acércala otra vez sin moverla. Si sigue igual, este teléfono no es compatible con ese chip.',
      }), { signal: control.signal })
      await lector.scan({ signal: control.signal })
      lectorNfc.current = control
      setMensaje(null)
      setModo('nfc')
    } catch (e) {
      control.abort()
      setMensaje({
        tipo: 'mal', texto: 'No se pudo activar el NFC',
        detalle: e.name === 'NotAllowedError' ? 'Permite el uso de NFC cuando Chrome lo pida.'
          : e.name === 'NotReadableError' ? 'Enciende el NFC en los ajustes del teléfono.'
            : 'Este teléfono no tiene un lector NFC compatible.',
      })
    }
  }

  const escrito = codigo.trim()
  // Recorrido a mostrar: el dato más reciente entre el último escaneo y la lista (otra fuente pudo moverlo)
  const codigoVisible = modo !== 'boton' ? actual?.paciente.codigo : !escrito && manilla
  const visible = [actual, ...pacientes].filter((r) => r && r.paciente.codigo === codigoVisible)
    .sort((a, b) => b.ultimo_registro - a.ultimo_registro)[0]
  const siguiente = visible?.pasos.find((p, i) => i > visible.pasos.findIndex((x) => x.estado === 'actual') && p.estado === 'pendiente')
  const esNueva = modo === 'nfc' || (modo === 'boton' && !escrito && manilla === NUEVA)

  return (
    <div className="escaner">
      <header className="escaner-cab">
        <h1>Escáner SIGED</h1>
        <a href="#">Ver tablero</a>
      </header>

      <div className="segmentado" role="group" aria-label="Forma de escanear">
        <button className={modo === 'boton' ? 'activo' : ''} aria-pressed={modo === 'boton'} onClick={() => sinNfc('boton')}>Simulación</button>
        <button className={modo === 'nfc' ? 'activo' : ''} aria-pressed={modo === 'nfc'} onClick={conNfc}>Tarjeta NFC</button>
        <button className={modo === 'qr' ? 'activo' : ''} aria-pressed={modo === 'qr'} onClick={() => sinNfc('qr')}>Cámara QR</button>
      </div>

      <div className={`escaner-mensaje ${mensaje?.tipo || ''}`} role="status" aria-live="assertive">
        <strong>{mensaje ? mensaje.texto : modo === 'nfc' ? 'Acerca la manilla al teléfono' : modo === 'qr' ? 'Muestra el QR a la cámara' : 'Listo para escanear'}</strong>
        <span>{mensaje ? mensaje.detalle : 'Cada lectura lleva al paciente a su siguiente paso.'}</span>
      </div>

      {modo === 'qr' && (
        <>
          <CamaraQR onCodigo={(c) => alLeer.current(c)}
            onError={(detalle) => setMensaje({ tipo: 'mal', texto: 'No se pudo leer el QR', detalle })} />
          <label className="campo">Esta cámara está en
            <select value={camara} onChange={(e) => { setCamara(e.target.value); setMensaje(null) }}>
              <option value="">Se mueve con el paciente (siguiente paso)</option>
              {Object.entries(LUGAR).map(([k, v]) => <option key={k} value={k}>Fija en {v}</option>)}
            </select>
          </label>
        </>
      )}

      {modo === 'boton' && (
        <button className="escaner-boton" disabled={ocupado || (escrito !== '' && escrito.length < 4)}
          onClick={() => escanear(escrito || (manilla === NUEVA ? tarjetaSimulada() : manilla))}>
          ESCANEAR
          <span>
            {escrito ? `Manilla ${escrito}` : manilla === NUEVA ? 'Llegada a Portería'
              : siguiente ? `${manilla} pasa a ${LUGAR[siguiente.punto]}` : manilla}
          </span>
        </button>
      )}
      {modo === 'nfc' && (
        <div className="escaner-boton escuchando">
          ACERCAR MANILLA
          <span>Pégala a la parte de atrás del teléfono</span>
        </div>
      )}

      {visible && (
        <section className="escaner-ruta" aria-label="Recorrido del paciente">
          <strong>{visible.paciente.codigo} · {visible.paciente.nombre}</strong>
          <p className="nota">
            {visible.paciente.edad} años · {visible.paciente.ruta_nombre}{visible.paciente.cama && ` · Cama ${visible.paciente.cama}`}
          </p>
          <ol>
            {visible.pasos.map((p) => <li key={p.punto} className={p.estado}>{LUGAR[p.punto]}</li>)}
          </ol>
        </section>
      )}

      {modo === 'boton' && (
        <section className="escaner-elegir">
          <label className="campo">Paciente
            <select value={manilla} onChange={(e) => { setManilla(e.target.value); setCodigo(''); setMensaje(null) }}>
              <option value={NUEVA}>Manilla nueva (paciente que llega)</option>
              {pacientes.map((r) => (
                <option key={r.paciente.id} value={r.paciente.codigo}>
                  {r.paciente.codigo} · {r.paciente.nombre} · {r.punto_actual}
                </option>
              ))}
              {manilla !== NUEVA && !pacientes.some((r) => r.paciente.codigo === manilla) && <option value={manilla}>{manilla}</option>}
            </select>
          </label>
          <form onSubmit={(e) => { e.preventDefault(); if (escrito.length >= 4) escanear(escrito) }}>
            <label className="campo">O pega el código de la manilla
              <input value={codigo} onChange={(e) => setCodigo(e.target.value)} placeholder="P-0015" maxLength={64}
                autoComplete="off" autoCapitalize="characters" />
            </label>
          </form>
        </section>
      )}

      {esNueva && (
        <div className="escaner-llegada">
          <span>Una manilla nueva entra por:</span>
          <div className="segmentado" role="group" aria-label="Ruta del paciente que llega">
            {[['cirugia_ambulatoria', 'Cirugía ambulatoria'], ['hospitalizacion', 'Hospitalización']].map(([v, t]) => (
              <button key={v} className={ruta === v ? 'activo' : ''} aria-pressed={ruta === v} onClick={() => setRuta(v)}>{t}</button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
