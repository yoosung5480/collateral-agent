import { createRoot } from 'react-dom/client'
import { Dashboard, JobFiles, number, Status, useDashboard } from './Dashboard'
import { Header } from './Header'

const headers = [
  '요청 시간',
  '업로드 파일',
  '상태 / 경과',
  '프레임워크 LLM',
  'RAG LLM',
  'Embedding',
  '산출물 위치',
]
const paths = [
  'uploadDir',
  'pipelineArtifactsDir',
  'finalOutputPath',
  'costSummaryPath',
  'ragIndexPath',
  'ragUsageSummaryPath',
]

function usd(value) {
  return '$' + Number(value || 0).toFixed(6)
}

function Usage({ summary, embedding = false }) {
  const usage = summary || {}
  const calls = embedding ? usage.embeddingCallCount : usage.llmCallCount
  const tokens = embedding ? usage.embeddingTokens : usage.totalTokens
  const cost = embedding ? usage.embeddingEstimatedCostUsd : usage.estimatedTotalCostUsd

  return (
    <div className="usage">
      <strong>{usd(cost)}</strong>
      <div>호출 {number(calls)}회</div>
      <div>토큰 {number(tokens)}</div>
      {!embedding && (
        <>
          <div>입력 {number(usage.inputTokens)}</div>
          <div>출력 {number(usage.outputTokens)}</div>
        </>
      )}
    </div>
  )
}

function DeveloperRow({ job }) {
  return (
    <tr>
      <td>{job.requestTime || '-'}</td>
      <td>
        <JobFiles files={job.inputFiles} />
      </td>
      <td>
        <Status status={job.status} />
        <div>{Math.round(job.elapsedSeconds || 0)}초</div>
        {job.error && <p className="error">{job.error}</p>}
      </td>
      <td>
        <Usage summary={job.costSummary} />
      </td>
      <td>
        <Usage summary={job.ragCostSummary?.llm} />
      </td>
      <td>
        <Usage summary={job.ragCostSummary?.embedding} embedding />
      </td>
      <td>
        {paths
          .filter((key) => job.paths?.[key])
          .map((key) => (
            <div className="artifact" key={key}>
              <strong>{key}</strong>
              <code>{job.paths[key]}</code>
            </div>
          ))}
      </td>
    </tr>
  )
}

function Developer() {
  const dashboard = useDashboard('/developer/dashboard')
  const { data } = dashboard
  const metrics = [
    ['metricDevJobs', '전체 작업', number(data.totalJobs)],
    ['metricDevCalls', 'LLM 호출', number(data.totalLlmCalls)],
    ['metricDevTokens', '토큰 합계', number(data.totalTokens)],
    ['metricDevCost', '예상 비용', usd(data.estimatedTotalCostUsd)],
  ]
  return (
    <>
      <Header developer />
      <main className="container">
        <div className="intro">
          <h1>개발자 대시보드</h1>
          <p>
            문서 분석, 질의응답, 임베딩의 사용량을 확인하세요. 실패한 작업도 중단 시점까지의 비용에
            포함됩니다.
          </p>
        </div>
        <Dashboard dashboard={dashboard} developer headers={headers} metrics={metrics} Row={DeveloperRow} />
      </main>
    </>
  )
}

createRoot(document.getElementById('root')).render(<Developer />)
