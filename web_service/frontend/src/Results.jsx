import { Clock3, FileDown, FileSpreadsheet, Timer } from 'lucide-react'
import { Markdown } from './Markdown'

function summary(job) {
  if (!job) return '작업 대기 중'
  if (job.status === 'completed') return '완료되었습니다. 결과 리포트에서 Excel 파일을 다운로드하세요.'
  if (job.status === 'failed') return '작업 처리 중 오류가 발생했습니다.'
  const active = job.steps.find((step) => step.status === 'running')
  return active ? active.label + ' 진행 중' : '작업 준비 중'
}

export function Progress({ job, uploading, disconnected }) {
  const progress = job?.status === 'completed' ? 100 : (job?.progress ?? 0)
  return (
    <section id="progressPanel" className="panel">
      <div className="section-head">
        <h2>
          <span className="step">02</span>진행 상황
        </h2>
        <span id="elapsedPill">
          <Timer size={17} /> {Math.round(job?.elapsedSeconds || 0)}초
        </span>
      </div>
      <div className="progress-summary" role="status">
        <strong id="jobSummary">{uploading ? '업로드 중…' : summary(job)}</strong>
        <span id="progressLabel">{progress}%</span>
      </div>
      <div className="progress-track">
        <div id="progressFill" style={{ width: progress + '%' }} />
      </div>
      {disconnected && <p role="alert">상태를 불러올 수 없어 다시 연결하고 있습니다.</p>}
      {!job && (
        <p className="standby">
          <Clock3 />
          작업을 시작하면 단계별 진행 상황이 표시됩니다.
        </p>
      )}
      <ol id="stepList">
        {job?.steps.map((step) => (
          <li key={step.id} className={'timeline-item ' + step.status}>
            <strong className="step-title">{step.label}</strong>
            <p className="step-detail">{step.detail || '대기 중'}</p>
          </li>
        ))}
      </ol>
      {job?.error && <p role="alert">{job.error}</p>}
    </section>
  )
}

function ReportBody({ job, uploading }) {
  if (uploading) return <p>문서를 업로드하고 있습니다.</p>
  if (job?.status === 'failed') return <p>업로드 문서와 입력 유형을 확인한 후 다시 시도해 주세요.</p>
  if (job?.status !== 'completed') return <p>Excel 생성이 완료되면 첫 결과 보고서가 표시됩니다.</p>
  return (
    <Markdown text={job.initialReport || '결과 리포트를 불러오는 중입니다. 잠시 후 새로고침해 주세요.'} />
  )
}

export function Report({ job, uploading }) {
  return (
    <section className="panel" id="report">
      <div className="section-head">
        <h2>
          <FileSpreadsheet />
          결과 리포트
        </h2>
        {job?.downloadUrl && (
          <a className="primary" href={job.downloadUrl}>
            <FileDown size={18} />
            Excel 다운로드
          </a>
        )}
      </div>
      <div id="reportCard">
        <ReportBody job={job} uploading={uploading} />
      </div>
    </section>
  )
}
