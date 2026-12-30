import { useEffect, useState } from 'react'
import { createJob, getJob } from './api'

const STORAGE_KEY = 'collateral:lastJobId'
const POLL_MS = 1200

export function useJob(latestId, refreshDashboard, notify) {
  const [id, setId] = useState(() => localStorage.getItem(STORAGE_KEY))
  const [job, setJob] = useState(null)
  const [missingId, setMissingId] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [disconnected, setDisconnected] = useState(false)

  useEffect(() => {
    // The dashboard may still contain a deleted job when a saved ID returns 404.
    if (!id && latestId && latestId !== missingId) setId(latestId)
  }, [id, latestId, missingId])

  useEffect(() => {
    if (!id) return
    localStorage.setItem(STORAGE_KEY, id)
    const controller = new AbortController()
    const { signal } = controller
    let timer

    async function poll() {
      try {
        const current = await getJob(id, signal)
        if (signal.aborted) return
        setJob(current)
        setDisconnected(false)
        if (['completed', 'failed'].includes(current.status)) {
          refreshDashboard()
          return
        }
      } catch (error) {
        if (signal.aborted) return
        if (error.status === 404) {
          localStorage.removeItem(STORAGE_KEY)
          setJob(null)
          setMissingId(id)
          setDisconnected(false)
          setId(null)
          refreshDashboard()
          return
        }
        setDisconnected(true)
      }
      timer = setTimeout(poll, POLL_MS)
    }

    poll()
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [id, refreshDashboard])

  async function submit(files) {
    setUploading(true)
    try {
      const created = await createJob(files)
      setJob(null)
      setDisconnected(false)
      setId(created.jobId)
      notify(created.requestTime + ' 요청이 접수되었습니다.')
      refreshDashboard()
    } catch {
      notify('작업 시작에 실패했습니다. 파일을 다시 확인해 주세요.')
    } finally {
      setUploading(false)
    }
  }

  function onIndexReady({ jobId, report, chunkCount }) {
    setJob((current) =>
      current?.jobId === jobId
        ? {
            ...current,
            initialReport: report || current.initialReport,
            ragReady: true,
            ragChunkCount: chunkCount,
          }
        : current,
    )
    refreshDashboard()
  }

  return { id, job, uploading, disconnected, submit, onIndexReady }
}
