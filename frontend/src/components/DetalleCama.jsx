import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { ROLES } from '../App.jsx'
import { fechaCorta, textoSla } from './MapaCamas.jsx'
import { duracionDias } from '../tiempo.js'

const INGRESO_VACIO = { edad: 60, diagnostico_cie10: 'J18.9', severidad: 2, tipo_ingreso: 'urgencias', procedimiento_quirurgico: 0 }

export default function DetalleCama({ cama, usuario, onCambio, onCerrar }) {
  const [historial, setHistorial] = useState([])
  const [mensaje, setMensaje] = useState('')
  const [ingreso, setIngreso] = useState(INGRESO_VACIO)
  const p = cama.paciente

  useEffect(() => {
    api.historial(cama.id).then(setHistorial).catch(() => setHistorial([]))
  }, [cama.id, cama.estado])

  const ejecutar = async (accion) => {
    try {
      await accion()
      setMensaje('')
      onCambio()
    } catch (e) {
      setMensaje(e.message)
    }
  }

  const acciones = cama.siguientes.filter((s) => s.estado !== 'OCUPADA' || cama.estado === 'EGRESO_PROBABLE')
  const puedeIngresar = ['DISPONIBLE', 'RESERVADA'].includes(cama.estado)
  const vencida = cama.sla_minutos && cama.minutos_en_estado > cama.sla_minutos

  return (
    <aside className="detalle">
      <div className="detalle-cab">
        <h2>Cama {cama.codigo}</h2>
        <button className="cerrar" onClick={onCerrar} aria-label="Cerrar">×</button>
      </div>

      <p className="estado-actual">
        {cama.estado_nombre} desde {fechaCorta(cama.estado_desde)}
        {cama.sla_minutos != null && (
          <span className={vencida ? 'rojo' : ''}>
            {' · '}{textoSla(cama.minutos_en_estado, cama.sla_minutos)}
            {vencida ? ' ⚠' : ''}
          </span>
        )}
      </p>

      {/* Información del paciente + predicción IA bien visible */}
      {p && (
        <div className="bloque paciente-info">
          <h3>
            {p.nombre || p.codigo}
            {p.edad != null && ` · ${p.edad} años`}
            {p.sexo && ` · ${p.sexo === 'F' ? 'Mujer' : 'Hombre'}`}
          </h3>
          <p className="meta">
            {p.codigo} · {p.grupo_diagnostico} ({p.diagnostico_cie10}) · severidad {p.severidad}
          </p>

          {p.prediccion && (
            <div className="prediccion destacada">
              <div>
                <span>Egreso probable (IA)</span>
                <strong>{fechaCorta(p.prediccion.egreso_probable)}</strong>
              </div>
              <div>
                <span>A más tardar</span>
                <strong>{fechaCorta(p.prediccion.egreso_a_mas_tardar)}</strong>
              </div>
              {p.prediccion.dias_transcurridos != null && (
                <div>
                  <span>Tiempo hospitalizado</span>
                  <strong>{duracionDias(p.prediccion.dias_transcurridos)}</strong>
                </div>
              )}
            </div>
          )}
          {p.prediccion?.fecha_egreso_medico && (
            <p>Fecha confirmada por el médico: {fechaCorta(p.prediccion.fecha_egreso_medico)}</p>
          )}
          <p className="nota">Estimación de apoyo para planear; el médico confirma o ajusta.</p>

          {usuario.rol === 'medico' && (
            <div className="botones">
              {[['estable', 'Estable'], ['alta_probable_24_48', 'Alta probable 24–48 h'], ['complicado', 'Complicado']].map(([v, t]) => (
                <button
                  key={v}
                  className={p.prediccion?.evolucion === v ? 'marcado' : ''}
                  onClick={() => ejecutar(() => api.evolucion(p.id, { usuario: usuario.usuario, evolucion: v }))}
                >
                  {t}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="bloque">
        <h3>Siguiente paso</h3>
        <div className="botones grandes">
          {acciones.map((s) => {
            const permitido = s.roles.includes(usuario.rol)
            return (
              <button
                key={s.estado}
                disabled={!permitido}
                title={permitido ? '' : `Lo registra: ${s.roles.map((r) => ROLES[r]).join(', ')}`}
                onClick={() => ejecutar(() => api.cambiarEstado(cama.id, { ...usuario, estado_nuevo: s.estado }))}
              >
                {s.nombre}
              </button>
            )
          })}
        </div>
        {acciones.some((s) => !s.roles.includes(usuario.rol)) && (
          <p className="nota">Los botones grises los registra otro rol. Cambia el rol arriba para la demostración.</p>
        )}
        <p className="nota">El alta, la facturación y la salida también se registran solas con el HIS y las antenas. Los botones quedan para las excepciones.</p>
      </div>

      {p && ['EGRESO_PROBABLE', 'ALTA_MEDICA'].includes(cama.estado) && (
        <div className="bloque paralelo">
          <h3>Trabajo en paralelo</h3>
          <p>Facturación puede adelantar la cuenta con los datos disponibles mientras se prepara el alta.</p>
          <p className="estado-prefactura">
            {p.prefactura?.lista
              ? `Cuenta lista desde ${fechaCorta(p.prefactura.lista)}: al dar el alta, la cama pasa directo a "Facturada".`
              : p.prefactura?.inicio
                ? `Prefactura en curso desde ${fechaCorta(p.prefactura.inicio)}.`
                : 'Prefactura sin iniciar.'}
          </p>
          {!p.prefactura?.lista && (
            <div className="botones">
              <button
                disabled={usuario.rol !== 'facturacion' || !!p.prefactura?.inicio}
                onClick={() => ejecutar(() => api.prefactura(p.id, { ...usuario, accion: 'iniciar' }))}
              >
                Iniciar prefactura
              </button>
              <button
                disabled={usuario.rol !== 'facturacion' || !p.prefactura?.inicio}
                onClick={() => ejecutar(() => api.prefactura(p.id, { ...usuario, accion: 'lista' }))}
              >
                Cuenta lista
              </button>
            </div>
          )}
          {usuario.rol !== 'facturacion' && !p.prefactura?.lista && (
            <p className="nota">Lo registra Facturación.</p>
          )}
        </div>
      )}

      {puedeIngresar && (
        <div className="bloque">
          <h3>Ingresar paciente</h3>
          <div className="formulario">
            <label>Edad<input type="number" value={ingreso.edad} onChange={(e) => setIngreso({ ...ingreso, edad: +e.target.value })} /></label>
            <label>Diagnóstico CIE-10<input value={ingreso.diagnostico_cie10} onChange={(e) => setIngreso({ ...ingreso, diagnostico_cie10: e.target.value })} /></label>
            <label>Severidad
              <select value={ingreso.severidad} onChange={(e) => setIngreso({ ...ingreso, severidad: +e.target.value })}>
                {[1, 2, 3, 4].map((n) => <option key={n}>{n}</option>)}
              </select>
            </label>
            <label>Tipo de ingreso
              <select value={ingreso.tipo_ingreso} onChange={(e) => setIngreso({ ...ingreso, tipo_ingreso: e.target.value })}>
                <option value="urgencias">Urgencias</option>
                <option value="programado">Programado</option>
                <option value="remision">Remisión</option>
                <option value="uci">Desde UCI</option>
              </select>
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={!!ingreso.procedimiento_quirurgico}
                onChange={(e) => setIngreso({ ...ingreso, procedimiento_quirurgico: e.target.checked ? 1 : 0 })}
              />
              Con procedimiento quirúrgico
            </label>
          </div>
          <button
            className="primario"
            disabled={!['admisiones', 'enfermeria', 'coordinacion'].includes(usuario.rol)}
            onClick={() => ejecutar(() => api.ingresar(cama.id, { ...usuario, ...ingreso }))}
          >
            Ingresar paciente
          </button>
        </div>
      )}

      {mensaje && <div className="error">{mensaje}</div>}

      <div className="bloque">
        <h3>Trazabilidad</h3>
        <ul className="historial">
          {historial.slice(0, 8).map((h, i) => (
            <li key={i}>
              <span>{fechaCorta(h.fecha)}</span> {h.a} · <em>{h.usuario} ({ROLES[h.rol] || h.rol})</em>
            </li>
          ))}
        </ul>
      </div>
    </aside>
  )
}
