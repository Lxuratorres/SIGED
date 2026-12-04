const BASE = import.meta.env.VITE_API_URL || ''

async function pedir(ruta, opciones = {}) {
  const r = await fetch(`${BASE}/api${ruta}`, {
    headers: { 'Content-Type': 'application/json' },
    ...opciones,
  })
  const datos = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(datos.detail ? JSON.stringify(datos.detail) : `Error ${r.status}`)
  return datos
}

export const api = {
  camas: () => pedir('/camas'),
  historial: (id) => pedir(`/camas/${id}/historial`),
  cambiarEstado: (id, cuerpo) => pedir(`/camas/${id}/estado`, { method: 'POST', body: JSON.stringify(cuerpo) }),
  ingresar: (id, cuerpo) => pedir(`/camas/${id}/ingreso`, { method: 'POST', body: JSON.stringify(cuerpo) }),
  evolucion: (id, cuerpo) => pedir(`/pacientes/${id}/evolucion`, { method: 'POST', body: JSON.stringify(cuerpo) }),
  pronostico: () => pedir('/pronostico'),
  reservas: () => pedir('/reservas'),
  crearReserva: (cuerpo) => pedir('/reservas', { method: 'POST', body: JSON.stringify(cuerpo) }),
  asignarReserva: (id, cuerpo) => pedir(`/reservas/${id}/asignar`, { method: 'POST', body: JSON.stringify(cuerpo) }),
  alertas: () => pedir('/alertas'),
  indicadores: () => pedir('/indicadores'),
}
