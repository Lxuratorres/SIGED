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
          return (
            <button
              key={c.id}
              className={`cama ${COLORES[c.estado]} ${seleccion === c.id ? 'sel' : ''} ${vencida ? 'vencida' : ''}`}
              onClick={() => onSeleccionar(c.id)}
            >
              <strong>{c.codigo}</strong>
              <span className="estado">{c.estado_nombre}</span>
              {c.paciente && (
                <span className="dato">
                  {c.paciente.codigo}
                  {['OCUPADA', 'EGRESO_PROBABLE'].includes(c.estado)
                    ? ` · egreso prob. ${fechaCorta(c.paciente.prediccion.egreso_probable)}`
                    : ' · alta en trámite'}
                </span>
              )}
              {c.sla_minutos && (
                <span className={`dato ${vencida ? 'rojo' : ''}`}>
                  {c.minutos_en_estado} / {c.sla_minutos} min {vencida ? '⚠' : ''}
                </span>
              )}
            </button>
          )
        })}
      </div>
    </section>
  )
}
