import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { ROLES } from '../App.jsx'
import { duracion } from '../tiempo.js'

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
              <div className="maximo" style={{ left: `${(100 * p.maximo_min) / escala}%` }} title={`Tiempo máximo: ${duracion(p.maximo_min)}`} />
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

const SEMAFORO = { verde: 'Dentro del máximo', amarillo: 'Hasta 50 % por encima', rojo: 'Más de 50 % por encima' }

function Cuello({ p, puesto }) {
  // La barra llega hasta 2 veces el máximo; la marca vertical es el máximo acordado
  const relleno = Math.min(p.promedio_min / p.maximo_min, 2) * 50
  return (
    <article className={`cuello-top ${p.semaforo}`}>
      <div className="cuello-cab">
        <span className={`semaforo ${p.semaforo}`} title={SEMAFORO[p.semaforo]} />
        <span className="puesto">{puesto}</span>
        <div>
          <strong>{p.nombre}</strong>
          <span className="nota">{p.grupo} · {ROLES[p.responsable] || p.responsable}</span>
        </div>
      </div>
      <p className="cuello-linea">
        Promedio <b>{duracion(p.promedio_min)}</b> (máx. {duracion(p.maximo_min)})
        <span className="flecha">→</span>
        <b>{p.casos_fuera} {p.unidad} afectad{p.unidad === 'camas' ? 'as' : 'os'}</b>
      </p>
      <div className="progreso" aria-label={`${duracion(p.promedio_min)} de ${duracion(p.maximo_min)}`}>
        <div className="progreso-relleno" style={{ width: `${relleno}%` }} />
        <div className="progreso-maximo" title={`Máximo: ${duracion(p.maximo_min)}`} />
      </div>
      <span className="nota">Se pasa {duracion(p.exceso_min)} en promedio · {p.casos_fuera} de {p.casos} casos fuera de tiempo</span>
    </article>
  )
}

export default function Cuellos() {
  const [d, setD] = useState(null)
  const [detalle, setDetalle] = useState(false)
  useEffect(() => {
    const cargar = () => api.cuellos().then(setD).catch(() => {})
    cargar()
    const t = setInterval(cargar, 6000)
    return () => clearInterval(t)
  }, [])
  if (!d) return <p className="vacio">Calculando tiempos por paso…</p>
  const r = d.resumen
  const retrasadas = r.camas_retrasadas_ahora

  return (
    <section className="cuellos">
      <div className="cuellos-tablero">
        <div className="perdido">
          <span className="etiqueta">Hoy</span>
          <p>Se están perdiendo</p>
          <strong>{r.minutos_perdidos_hoy ? duracion(r.minutos_perdidos_hoy) : '0 min'}</strong>
          <p>de cama por retrasos</p>
          <span className="nota">
            {retrasadas.length
              ? `${retrasadas.length === 1 ? 'Cama retrasada' : 'Camas retrasadas'} ahora: ${retrasadas.join(', ')}`
              : 'Ninguna cama está retrasada en este momento'}
          </span>
        </div>
        <div className="top">
          <h3>Los 3 cuellos de botella más grandes</h3>
          {r.top.length
            ? r.top.map((p, i) => <Cuello key={`${p.grupo}-${p.clave}`} p={p} puesto={i + 1} />)
            : <p className="hallazgo bueno">Todos los pasos están, en promedio, dentro de su tiempo máximo.</p>}
          <div className="leyenda-semaforo">
            {Object.entries(SEMAFORO).map(([k, t]) => <span key={k}><i className={`semaforo ${k}`} />{t}</span>)}
          </div>
        </div>
      </div>

      <button className="ver-detalle" onClick={() => setDetalle(!detalle)} aria-expanded={detalle}>
        {detalle ? 'Ocultar el detalle por paso' : 'Ver el detalle por paso'}
      </button>
      {detalle && (
        <>
          <p className="explica">
            Cada barra es el tiempo promedio que toma un paso; la línea vertical es su tiempo máximo acordado.
            Los valores se calculan con los registros de SIGED (en el prototipo, con datos de demostración).
          </p>
          <Grupo titulo="De alta médica a cama disponible" nota={`Total promedio: ${duracion(d.cama.total_min)}`} pasos={d.cama.pasos} />
          {Object.entries(d.recorrido).map(([k, rr]) => (
            <Grupo key={k} titulo={`Recorrido del paciente · ${rr.nombre}`} nota="Esperas entre un punto y el siguiente" pasos={rr.pasos} />
          ))}
        </>
      )}
    </section>
  )
}
