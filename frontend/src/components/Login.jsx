import { useRef, useState } from 'react'
import { api } from '../api.js'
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
  const campoClave = useRef(null)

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
        </section>
      </div>
      <footer className="pie">Prototipo con pacientes ficticios y datos de demostración · Desarrollado por CODNOVA</footer>
    </main>
  )
}
