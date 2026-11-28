import './FilePicker.css'

interface Props {
  accept: string
  file: File | undefined
  action: string
  onChange: (file: File | undefined) => void
}

/** Selector de archivo con la identidad de EduMatch. Va dentro de un <label> que lo nombra. */
export function FilePicker({ accept, file, action, onChange }: Props) {
  return (
    <span className="file-picker">
      <input className="file-picker-input" type="file" accept={accept} required onChange={(e) => onChange(e.target.files?.[0])} />
      <span className="file-picker-action" aria-hidden="true">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 16V4M7 9l5-5 5 5M5 20h14" />
        </svg>
        {action}
      </span>
      <span className={file ? 'file-picker-name has-file' : 'file-picker-name'}>{file?.name ?? 'Ningún archivo seleccionado'}</span>
    </span>
  )
}
