import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Chat } from './Chat'
import { Dashboard, useDashboard } from './Dashboard'
import { Header } from './Header'
import { Progress, Report } from './Results'
import { Upload } from './Upload'
import { useJob } from './useJob'
import './workspace.css'

function App() {
  const [toast, setToast] = useState(null)
  const notify = (message) => setToast({ message })
  const dashboard = useDashboard('/dashboard')
  const latestId = dashboard.data.jobs[0]?.jobId
  const { id, job, uploading, disconnected, submit, onIndexReady } = useJob(
    latestId,
    dashboard.refresh,
    notify,
  )
  const running = job?.status === 'running' || job?.status === 'queued' || (id && !job && !disconnected)

  useEffect(() => {
    // 기존 모바일·태블릿 링크가 통합 화면에서도 같은 섹션으로 이동하도록 한다.
    function scrollToSection() {
      const section = location.hash.replace(/^#(mobile-|tablet-)?/, '')
      document.getElementById(section)?.scrollIntoView()
    }
    scrollToSection()
    window.addEventListener('hashchange', scrollToSection)
    return () => window.removeEventListener('hashchange', scrollToSection)
  }, [])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), 3200)
    return () => clearTimeout(timer)
  }, [toast])

  return (
    <>
      <Header />
      <main className="container">
        <div className="intro">
          <h1>담보물배분표 자동 작성</h1>
          <p>등기부등본, 감정평가서, 저당목록을 대조해 하나의 Excel 파일로 정리합니다.</p>
        </div>
        <Upload uploading={uploading} running={running} submit={submit} notify={notify} />
        <div className="workspace">
          <Progress job={job} uploading={uploading} disconnected={disconnected} />
          <Chat key={id} job={job} onIndexReady={onIndexReady} notify={notify} />
        </div>
        <Report job={job} uploading={uploading} />
        <Dashboard dashboard={dashboard} />
      </main>
      {toast && (
        <div role="status" id="toast">
          {toast.message}
        </div>
      )}
    </>
  )
}

createRoot(document.getElementById('root')).render(<App />)
