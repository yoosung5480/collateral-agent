import { useCallback, useEffect, useState } from 'react'
import { ListFilter, RefreshCw } from 'lucide-react'
import { request } from './api'
import { fileLabel } from './documents'

export function useDashboard(path) {
  const [data, setData] = useState({ jobs: [] })
  const [unavailable, setUnavailable] = useState(false)
  const [version, setVersion] = useState(0)
  const refresh = useCallback(() => setVersion((value) => value + 1), [])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    let timer

    async function load() {
      try {
        const response = await request(path, { signal })
        setData(response)
        setUnavailable(false)
      } catch {
        if (!signal.aborted) setUnavailable(true)
      }
      if (!signal.aborted) timer = setTimeout(load, 8000)
    }

    load()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [path, version])

  return { data, unavailable, refresh }
}

export function number(value) {
  return Number(value || 0).toLocaleString('ko-KR')
}

export function JobFiles({ files }) {
  return (
    <div className="file-list">
      {Object.entries(files).map(([key, file]) => (
        <div key={key}>
          <strong>{fileLabel(key)}</strong> {file}
        </div>
      ))}
    </div>
  )
}

const statusLabels = { queued: '대기', running: '진행 중', completed: '완료', failed: '실패' }

export function Status({ status }) {
  return <span className={'status-chip ' + status}>{statusLabels[status] || status}</span>
}

function JobRow({ job }) {
  return (
    <tr>
      <td>{job.requestTime || '-'}</td>
      <td>
        <JobFiles files={job.inputFiles} />
      </td>
      <td>
        <Status status={job.status} />
      </td>
      <td>{job.progress}%</td>
      <td>{job.currentStep}</td>
      <td>{job.downloadUrl ? <a href={job.downloadUrl}>Excel</a> : '-'}</td>
    </tr>
  )
}

export function Dashboard({ dashboard, developer = false, metrics, headers, Row = JobRow }) {
  const { data, unavailable, refresh } = dashboard
  const columns = headers || ['요청 시간', '업로드 파일', '상태', '진행률', '현재 단계', '결과']
  const totals = metrics || [
    ['metricJobs', '전체 작업', number(data.totalJobs)],
    ['metricCompleted', '완료', number(data.completedJobs)],
    ['metricRunning', '진행 중', number(data.runningJobs)],
    ['metricFailed', '실패', number(data.failedJobs)],
  ]

  return (
    <section className="panel" id={developer ? 'developerDashboard' : 'dashboard'}>
      <div className="section-head">
        <h2>
          <ListFilter />
          {developer ? '비용·토큰 사용량' : '작업 현황'}
        </h2>
        <button id={developer ? 'refreshDeveloperDashboard' : 'refreshDashboard'} onClick={refresh}>
          <RefreshCw size={16} />
          새로고침
        </button>
      </div>
      {unavailable && <p role="alert">작업 현황을 불러올 수 없습니다. 잠시 후 다시 시도해 주세요.</p>}
      <div className="metrics">
        {totals.map(([id, label, value]) => (
          <div key={id}>
            <small>{label}</small>
            <strong id={id}>{value}</strong>
          </div>
        ))}
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {columns.map((label) => (
                <th key={label}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody id={developer ? 'developerRows' : 'dashboardRows'}>
            {data.jobs.map((job) => (
              <Row key={job.jobId} job={job} />
            ))}
            {!data.jobs.length && (
              <tr>
                <td className="empty" colSpan={columns.length}>
                  아직 작업이 없습니다.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  )
}
