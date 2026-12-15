import { useEffect, useRef, useState } from 'react'
import QRCode from 'qrcode'

// QR de respaldo por si falla la manilla. Solo lleva el código del paciente: sus datos se consultan
// en SIGED con sesión iniciada, así que una foto del QR no revela nada.
export default function CodigoQR({ paciente, onCerrar }) {
  const [imagen, setImagen] = useState('')
  const ventana = useRef(null)

  useEffect(() => { ventana.current.showModal() }, [])
  useEffect(() => {
    QRCode.toDataURL(paciente.codigo, { width: 560, margin: 4, errorCorrectionLevel: 'H' }).then(setImagen)
  }, [paciente.codigo])

  return (
    <dialog ref={ventana} className="ventana-qr" onClose={onCerrar} aria-label={`QR de ${paciente.codigo}`}>
      <strong>{paciente.codigo} · {paciente.nombre}</strong>
      {imagen && <img src={imagen} alt={`Código QR del paciente ${paciente.codigo}`} />}
      <p className="nota">Solo lleva el código. Los datos del paciente se ven dentro de SIGED.</p>
      <button className="primario" onClick={() => ventana.current.close()}>Cerrar</button>
    </dialog>
  )
}
