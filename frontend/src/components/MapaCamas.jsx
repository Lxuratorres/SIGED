export const COLORES = {
  OCUPADA: 'ocupada',
  EGRESO_PROBABLE: 'egreso',
  ALTA_MEDICA: 'liberando',
  FACTURADA: 'liberando',
  PACIENTE_SALIO: 'liberando',
  LIMPIEZA: 'limpieza',
  ALISTAMIENTO: 'limpieza',
  DISPONIBLE: 'disponible',
  RESERVADA: 'reservada',
}

const LEYENDA = [
  ['ocupada', 'Ocupada'],
  ['egreso', 'Egreso probable'],
  ['liberando', 'Alta en trámite'],
  ['limpieza', 'Limpieza / alistamiento'],
  ['disponible', 'Disponible'],
  ['reservada', 'Reservada'],
]

export function fechaCorta(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('es-CO', { weekday: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}

/** Formato legible de tiempo: "7 min" o "2 h 15 min" */
export function duracionCorta(min) {
  if (min == null) return ''
  const m = Math.round(min)
  if (m < 60) return `${m} min`
  const h = Math.floor(m / 60)
  const r = m % 60
  return r ? `${h} h ${r} min` : `${h} h`
}

/** Texto humano del SLA: "lleva 7 min (máx. 2 h)" */
export function textoSla(minutos, slaMinutos) {
  if (slaMinutos == null) return null
  const lleva = duracionCorta(minutos)
  const max = duracionCorta(slaMinutos)
  return `lleva ${lleva} (máx. ${max})`
}

export default function MapaCamas({ camas, seleccion, onSeleccionar }) {
  return (
    <section className="mapa">
      <div className="leyenda">
        {LEYENDA.map(([c, t]) => (
          <span key={c}><i className={`punto ${c}`} />{t}</span>
        ))}
      </div>
      <div className="grilla">
        {camas.map((c) => {
          const vencida = c.sla_minutos && c.minutos_en_estado > c.sla_minutos
          const p = c.paciente
          return (
            <button
              key={c.id}
              className={`cama ${COLORES[c.estado]} ${seleccion === c.id ? 'sel' : ''} ${vencida ? 'vencida' : ''}`}
              onClick={() => onSeleccionar(c.id)}
            >
              <strong>{c.codigo}</strong>
              <span className="estado">{c.estado_nombre}</span>

              {p && (
                <span className="dato paciente-mini">
                  {p.nombre ? p.nombre.split(' ').slice(0, 2).join(' ') : p.codigo}
                  {p.edad != null && ` · ${p.edad}a`}
                  {p.sexo && ` · ${p.sexo === 'F' ? 'Mujer' : 'Hombre'}`}
                </span>
              )}

              {p && ['OCUPADA', 'EGRESO_PROBABLE'].includes(c.estado) && p.prediccion?.egreso_probable && (
                <span className="dato egreso-ia">
                  Egreso prob. {fechaCorta(p.prediccion.egreso_probable)}
                </span>
              )}

              {p && !['OCUPADA', 'EGRESO_PROBABLE'].includes(c.estado) && (
                <span className="dato">Alta en trámite</span>
              )}

              {c.sla_minutos != null && (
                <span className={`dato ${vencida ? 'rojo' : ''}`}>
                  {textoSla(c.minutos_en_estado, c.sla_minutos)}
                  {vencida ? ' ⚠' : ''}
                </span>
              )}
            </button>
          )
        })}
      </div>
    </section>
  )
}
