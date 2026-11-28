import { useEffect, useState } from 'react'
import { token } from '../api/http'

/** Muestra el comprobante (imagen o PDF) descargándolo con la sesión del usuario. */
export function ReceiptImage({ receiptId }: { receiptId: string }) {
  const [url, setUrl] = useState<string>()
  const [type, setType] = useState('')
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let active = true
    let objectUrl: string | undefined
    setUrl(undefined)
    setFailed(false)
    const headers: Record<string, string> = {}
    const current = token.get()
    if (current) headers.Authorization = `Bearer ${current}`
    fetch(`/api/v1/receipts/${receiptId}/download`, { headers, credentials: 'include' })
      .then((response) => (response.ok ? response.blob() : Promise.reject(new Error(String(response.status)))))
      .then((blob) => {
        if (!active) return
        objectUrl = URL.createObjectURL(blob)
        setType(blob.type)
        setUrl(objectUrl)
      })
      .catch(() => active && setFailed(true))
    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [receiptId])

  if (failed) return <p className="muted">No se pudo cargar el comprobante.</p>
  if (!url) return <p className="muted">Cargando comprobante</p>
  return type === 'application/pdf' ? (
    <iframe src={url} title="Comprobante" className="receipt-file" />
  ) : (
    <a href={url} target="_blank" rel="noreferrer">
      <img src={url} alt="Comprobante enviado por la familia" className="receipt-file" />
    </a>
  )
}
