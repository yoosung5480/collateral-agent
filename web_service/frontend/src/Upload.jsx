import { useState } from 'react'
import { ArrowRight, Building2, ChartColumn, Check, ListChecks, UploadCloud } from 'lucide-react'
import { documents } from './documents'

const icons = { registry: Building2, appraisal: ChartColumn, mortgageList: ListChecks }

function formatBytes(bytes) {
  const units = ['B', 'KB', 'MB', 'GB']
  let unit = 0
  while (bytes >= 1024 && unit < units.length - 1) {
    bytes /= 1024
    unit++
  }
  return bytes.toFixed(unit ? 1 : 0) + ' ' + units[unit]
}

function Dropzone({ doc, file, onSelect, notify, disabled }) {
  const [dragging, setDragging] = useState(false)
  const { title, description, kind } = doc
  const Icon = icons[kind]

  function select(candidate) {
    if (disabled || !candidate) return
    if (candidate.type !== 'application/pdf' && !/\.pdf$/i.test(candidate.name)) {
      notify(title + '은 PDF 파일만 업로드할 수 있습니다.')
      return
    }
    onSelect(candidate)
  }

  return (
    <label
      className="dropzone"
      data-kind={kind}
      data-ready={!!file}
      data-dragging={dragging}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragging(false)
        select(e.dataTransfer.files[0])
      }}
    >
      <input
        id={kind + 'Input'}
        type="file"
        accept="application/pdf,.pdf"
        disabled={disabled}
        aria-label={title}
        onChange={(e) => select(e.target.files[0])}
      />
      <span className="doc-icon">{file ? <Check /> : <Icon />}</span>
      <span className="doc-info">
        <strong>{title}</strong>
        <span className="file-status" id={kind + 'Name'}>
          {file ? file.name + ' · ' + formatBytes(file.size) : description}
        </span>
      </span>
      <span className="file-action">
        <UploadCloud size={17} />
        {file ? '파일 변경' : '파일 찾기'}
      </span>
    </label>
  )
}

export function Upload({ uploading, running, submit, notify }) {
  const [files, setFiles] = useState({})
  const count = Object.keys(files).length
  return (
    <section className="panel" id="automation">
      <div className="section-head">
        <h2>
          <span className="step">01</span>문서 업로드
        </h2>
        <span className="count" aria-live="polite">
          {count} / 3 선택
        </span>
      </div>
      <div className="documents">
        {documents.map((doc) => (
          <Dropzone
            key={doc.kind}
            doc={doc}
            file={files[doc.kind]}
            notify={notify}
            disabled={uploading}
            onSelect={(file) => setFiles((current) => ({ ...current, [doc.kind]: file }))}
          />
        ))}
      </div>
      <div className="upload-actions">
        <p>각 문서를 클릭하거나 PDF를 끌어 놓으세요.</p>
        <button
          className="primary"
          id="startButton"
          onClick={() => submit(files)}
          disabled={count < documents.length || uploading || running}
        >
          {uploading ? '업로드 중…' : running ? '분석 진행 중' : 'Excel 자동화 시작'}
          <ArrowRight size={18} />
        </button>
      </div>
    </section>
  )
}
