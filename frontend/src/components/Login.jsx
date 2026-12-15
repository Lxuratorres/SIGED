import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { ROLES } from '../App.jsx'
import Logo from './Logo.jsx'

// El mismo trazo del recorrido del paciente, como presentación de SIGED
const CAMINO = [
  ['Portería', 'El paciente llega'],
  ['Admisión', 'Se asigna su cama'],
  ['Habitación', 'Cada área registra su paso'],
  ['Alta y salida', 'La cama vuelve a estar lista'],
]

export default function Login({ aviso, onEntrar }) {
  const [correo, setCorreo] = useState('')
  const [clave, setClave] = useState('')
  const [verClave, setVerClave] = useState(false)
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [cuentas, setCuentas] = useState([])
  const campoClave = useRef(null)

  useEffect(() => { api.cuentasDemo().then(setCuentas).catch(() => {}) }, [])

  const entrar = async (e) => {
    e.preventDefault()
    setEnviando(true)
    setError('')
    try {
      onEntrar(await api.login(correo, clave))
    } catch (err) {
      setEnviando(false)
      if (err.estado === 401) {
        setError(err.message)
        setClave('')
        campoClave.current?.focus()
      } else {
        setError('No hay conexión con el servidor de SIGED. Intenta de nuevo en unos segundos.')
      }
    }
  }

  const elegir = (c) => { setCorreo(c.correo); setError(''); campoClave.current?.focus() }

  return (
    <main className="login">
      <div className="login-tarjeta">
        <section className="login-marca">
          <div className="marca">
            <Logo size={48} />
            <span className="login-nombre">SIGED</span>
          </div>
          <p className="login-lema">Cada paciente con su recorrido.<br />Cada cama a tiempo.</p>
          <ol className="login-camino">
            {CAMINO.map(([punto, detalle]) => (
              <li key={punto}><strong>{punto}</strong><span>{detalle}</span></li>
            ))}
          </ol>
        </section>

        <section className="login-acceso">
          <h1>Iniciar sesión</h1>
          <p className="nota">Entra con tu correo. SIGED abre las secciones de tu área.</p>
          {aviso && !error && <div className="login-aviso" role="status">{aviso}</div>}
          {error && <div className="error" role="alert">{error}</div>}

          <form onSubmit={entrar}>
            <label className="campo" htmlFor="correo">Correo</label>
            <input id="correo" type="email" autoComplete="username" required autoFocus
              value={correo} onChange={(e) => setCorreo(e.target.value)} />
            <label className="campo" htmlFor="clave">Contraseña</label>
            <div className="login-clave">
              <input id="clave" ref={campoClave} type={verClave ? 'text' : 'password'} autoComplete="current-password" required
                value={clave} onChange={(e) => setClave(e.target.value)} />
              <button type="button" onClick={() => setVerClave(!verClave)}
                aria-label={verClave ? 'Ocultar contraseña' : 'Mostrar contraseña'}>
                {verClave ? 'Ocultar' : 'Mostrar'}
              </button>
            </div>
            <button className="primario grande" disabled={enviando}>{enviando ? 'Entrando…' : 'Entrar'}</button>
          </form>

          {cuentas.length > 0 && (
            <div className="login-demo">
              <span className="nota">Cuentas de demostración: elige un rol para llenar el correo</span>
              <div className="login-roles">
                {cuentas.map((c) => (
                  <button key={c.correo} type="button" className={c.correo === correo ? 'activa' : ''}
                    aria-pressed={c.correo === correo} title={c.correo} onClick={() => elegir(c)}>
                    {ROLES[c.rol]}
                  </button>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>
      <footer className="pie">Prototipo con pacientes ficticios y datos de demostración · Desarrollado por CODNOVA</footer>
    </main>
  )
}
