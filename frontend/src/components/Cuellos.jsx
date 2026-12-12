import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { ROLES } from '../App.jsx'
import { duracion } from './Recorrido.jsx'

function Grupo({ titulo, nota, pasos }) {
  const conDatos = pasos.filter((p) => p.promedio_min != null)
  const escala = Math.max(1, ...conDatos.map((p) => Math.max(p.promedio_min, p.maximo_min))) * 1.08
  const cuello = pasos.find((p) => p.cuello)
  return (
    <article className="grupo-cuellos">
      <header>
        <h3>{titulo}</h3>
        {nota && <span className="nota">{nota}</span>}
      </header>
      <p className={`hallazgo ${cuello ? 'malo' : 'bueno'}`}>
        {cuello
          ? <>Cuello de botella: <b>{cuello.nombre}</b>. Tarda en promedio {duracion(cuello.promedio_min)}, {duracion(cuello.exceso_min)} más que su tiempo máximo. Responsable: {ROLES[cuello.responsable] || cuello.responsable}.</>
          : 'Todos los pasos están, en promedio, dentro de su tiempo máximo.'}
      </p>
      <div className="barras">
        {pasos.map((p) => (
          <div key={p.clave} className={`fila-barra ${p.cuello ? 'cuello' : ''} ${p.exceso_min > 0 ? 'pasado' : ''}`}>
            <div className="rotulo">
              <strong>{p.nombre}</strong>
              <span>{ROLES[p.responsable] || p.responsable}</span>
            </div>
            <div className="pista">
              {p.promedio_min != null && <div className="relleno" style={{ width: `${(100 * p.promedio_min) / escala}%` }} />}
              <div className="maximo" style={{ left: `${(100 * p.maximo_min) / escala}%` }} title={`Tiempo máximo: ${p.maximo_min} min`} />
            </div>
            <div className="valor">
              {p.promedio_min == null ? <span className="nota">sin datos</span> : (
                <>
                  <strong>{duracion(p.promedio_min)}</strong>
                  <span>máx. {duracion(p.maximo_min)} · {p.fuera_de_tiempo_pct}% fuera de tiempo · {p.casos} casos</span>
                </>
              )}
            </div>
            {p.cuello ? <span className="chip rojo">Cuello de botella</span> : <span />}
          </div>
        ))}
      </div>
    </article>
  )
}

export default function Cuellos() {
  const [d, setD] = useState(null)
  useEffect(() => {
    const cargar = () => api.cuellos().then(setD).catch(() => {})
    cargar()
    const t = setInterval(cargar, 6000)
    return () => clearInterval(t)
  }, [])
  if (!d) return <p className="vacio">Calculando tiempos por paso…</p>

  return (
    <section>
      <p className="explica">
        Cada barra es el tiempo promedio que toma un paso; la línea vertical es su tiempo máximo acordado.
        El cuello de botella es el paso que más se pasa de ese máximo. Los valores se calculan con los registros de SIGED
        (en el prototipo, con datos de demostración).
      </p>
      <Grupo titulo="De alta médica a cama disponible" nota={`Total promedio: ${duracion(d.cama.total_min)}`} pasos={d.cama.pasos} />
      {Object.entries(d.recorrido).map(([k, r]) => (
        <Grupo key={k} titulo={`Recorrido del paciente · ${r.nombre}`} nota="Esperas entre un punto y el siguiente" pasos={r.pasos} />
      ))}
    </section>
  )
}
