const BASE = import.meta.env.VITE_API_URL || ''

async function pedir(ruta, opciones = {}) {
  const r = await fetch(`${BASE}/api${ruta}`, {
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include', // la sesión viaja en una cookie HttpOnly
    ...opciones,
  })
  const datos = await r.json().catch(() => ({}))
  if (!r.ok) {
    if (r.status === 401 && !ruta.startsWith('/auth/')) window.dispatchEvent(new Event('siged:sesion-vencida'))
    const error = new Error(typeof datos.detail === 'string' ? datos.detail : datos.detail ? JSON.stringify(datos.detail) : `Error ${r.status}`)
    error.estado = r.status
    throw error
  }
  return datos
}

const post = (ruta, cuerpo) => pedir(ruta, { method: 'POST', body: JSON.stringify(cuerpo) })

export const api = {
  login: (correo, clave) => post('/auth/login', { correo, clave }),
  yo: () => pedir('/auth/yo'),
  salir: () => post('/auth/salir', {}),
  camas: () => pedir('/camas'),
  historial: (id) => pedir(`/camas/${id}/historial`),
  cambiarEstado: (id, cuerpo) => post(`/camas/${id}/estado`, cuerpo),
  ingresar: (id, cuerpo) => post(`/camas/${id}/ingreso`, cuerpo),
  evolucion: (id, cuerpo) => post(`/pacientes/${id}/evolucion`, cuerpo),
  prefactura: (id, cuerpo) => post(`/pacientes/${id}/prefactura`, cuerpo),
  pronostico: () => pedir('/pronostico'),
  reservas: () => pedir('/reservas'),
  crearReserva: (cuerpo) => post('/reservas', cuerpo),
  catalogosReservas: () => pedir('/reservas/catalogos'),
  asignarReserva: (id, cuerpo) => post(`/reservas/${id}/asignar`, cuerpo),
  alertas: () => pedir('/alertas'),
  notificaciones: () => pedir('/notificaciones'),
  alertaVista: (id) => post(`/alertas/${id}/vista`, {}),
  llamar: (alertaId, real = false) => post(`/alertas/${alertaId}/llamada${real ? '?real=true' : ''}`, {}),
  seguirLlamada: (id) => pedir(`/llamadas/${id}/seguimiento`),
  colgarLlamada: (id) => post(`/llamadas/${id}/colgar`, {}),
  preguntas: () => pedir('/preguntas'),
  responderPregunta: (id, respuesta) => post(`/preguntas/${id}/respuesta`, { respuesta }),
  responderLlamada: (id, respuesta) => post(`/llamadas/${id}/respuesta`, { respuesta }),
  ajustesLlamadas: () => pedir('/llamadas/ajustes'),
  cambiarIntentos: (intentos) => post('/llamadas/ajustes', { intentos }),
  dejarPendiente: (id) => post(`/llamadas/${id}/pendiente`, {}),
  telegram: () => pedir('/telegram'),
  enlaceTelegram: () => post('/telegram/enlace', {}),
  causasLlamadas: () => pedir('/llamadas/causas'),
  indicadores: () => pedir('/indicadores'),
  // Recorrido del paciente y captura automática
  recorridos: (ruta) => pedir(`/recorridos${ruta ? `?ruta=${ruta}` : ''}`),
  configRecorrido: () => pedir('/recorrido/config'),
  lectura: (cuerpo) => post('/lecturas', cuerpo),
  hl7: (mensaje) => pedir('/hl7/v2', { method: 'POST', body: mensaje, headers: { 'Content-Type': 'text/plain' } }),
  simularLlegada: () => post('/simulador/llegada', {}),
  simularSiguiente: (paciente_id) => post('/simulador/siguiente', paciente_id ? { paciente_id } : {}),
  cuellos: () => pedir('/cuellos'),
}
