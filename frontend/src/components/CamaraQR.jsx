import { useEffect, useRef } from 'react'
import jsQR from 'jsqr'

const CADA_MS = 200
const FUERA_MS = 3000 // el mismo QR cuenta otra vez solo si dejó de verse este tiempo

/** Muestra la cámara y avisa cada vez que aparece un QR. Dejarlo quieto frente a la cámara es una sola lectura. */
export default function CamaraQR({ onCodigo, onError }) {
  const video = useRef(null)
  const avisar = useRef({})
  avisar.current = { onCodigo, onError }

  useEffect(() => {
    let flujo, reloj, cerrado = false
    const visto = { codigo: '', hora: 0 }
    const lienzo = document.createElement('canvas')
    const ctx = lienzo.getContext('2d', { willReadFrequently: true })

    const revisar = () => {
      const v = video.current
      if (!v?.videoWidth) return
      const escala = Math.min(1, 640 / v.videoWidth)
      lienzo.width = Math.round(v.videoWidth * escala)
      lienzo.height = Math.round(v.videoHeight * escala)
      ctx.drawImage(v, 0, 0, lienzo.width, lienzo.height)
      const { data, width, height } = ctx.getImageData(0, 0, lienzo.width, lienzo.height)
      const codigo = jsQR(data, width, height)?.data.trim()
      if (!codigo) return
      const ahora = Date.now()
      const esNuevo = codigo !== visto.codigo || ahora - visto.hora > FUERA_MS
      visto.codigo = codigo
      visto.hora = ahora
      if (!esNuevo) return
      if (/^P-\d+$/.test(codigo)) avisar.current.onCodigo(codigo)
      else avisar.current.onError('Ese QR no es de un paciente de SIGED.')
    }

    const abrir = async () => {
      if (!navigator.mediaDevices) {
        avisar.current.onError('Para usar la cámara, abre esta página con una dirección https://')
        return
      }
      try {
        flujo = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
        if (cerrado) { flujo.getTracks().forEach((t) => t.stop()); return }
        video.current.srcObject = flujo
        reloj = setInterval(revisar, CADA_MS)
      } catch (e) {
        avisar.current.onError(e.name === 'NotAllowedError' ? 'Permite el uso de la cámara en el navegador.'
          : 'No hay una cámara disponible o la está usando otro programa.')
      }
    }
    abrir()
    return () => {
      cerrado = true
      clearInterval(reloj)
      flujo?.getTracks().forEach((t) => t.stop())
    }
  }, [])

  return <video ref={video} className="escaner-camara" autoPlay playsInline muted aria-label="Vista de la cámara" />
}
