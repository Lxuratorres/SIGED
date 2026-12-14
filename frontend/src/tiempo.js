/**
 * Formato único de tiempos en SIGED, sin decimales:
 *   45 min · 2 h · 2 h 15 min · 1 día · 3 días 4 h
 * Recibe minutos.
 */
export function duracion(min) {
  if (min == null || Number.isNaN(min)) return ''
  const m = Math.max(0, Math.round(min))
  if (m < 60) return `${m} min`
  if (m < 1440) {
    const h = Math.floor(m / 60)
    const r = m % 60
    return r ? `${h} h ${r} min` : `${h} h`
  }
  const d = Math.floor(m / 1440)
  const h = Math.round((m % 1440) / 60)
  if (h === 24) return `${d + 1} días`
  const dias = d === 1 ? '1 día' : `${d} días`
  return h ? `${dias} ${h} h` : dias
}

/** Igual que duracion, pero recibe horas (por ejemplo 8.5 -> "8 h 30 min"). */
export const duracionHoras = (h) => (h == null ? '' : duracion(h * 60))

/** Igual que duracion, pero recibe días (por ejemplo 0.3 -> "7 h"). */
export const duracionDias = (d) => (d == null ? '' : duracion(d * 1440))
