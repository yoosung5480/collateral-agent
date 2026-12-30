import { useEffect, useRef, useState } from 'react'
import { MessagesSquare, Send } from 'lucide-react'
import { ask, buildIndex } from './api'
import { Markdown } from './Markdown'

function Message({ role, message, sources }) {
  return (
    <div className={'message ' + role}>
      <strong>{role === 'user' ? '나' : '분석 어시스턴트'}</strong>
      <div className="message-content">{role === 'user' ? message : <Markdown text={message} />}</div>
      {sources?.length > 0 && (
        <>
          <strong>주요 출처</strong>
          <ol>
            {sources.slice(0, 3).map(({ source, jsonPath }, index) => (
              <li key={index}>
                {source} {jsonPath}
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  )
}

export function Chat({ job, onIndexReady, notify }) {
  const [building, setBuilding] = useState(false)
  const [question, setQuestion] = useState('')
  const [sending, setSending] = useState(false)
  const [conversation, setConversation] = useState([])
  const messages = useRef(null)

  const history = job?.chatHistory || []
  const showReport = job?.initialReport && !history.some((item) => item.type === 'initial_report')
  const ready = job?.ragReady
  const canAsk = ready && !sending

  useEffect(() => {
    messages.current.scrollTop = messages.current.scrollHeight
  }, [history.length, showReport, conversation, sending])

  async function prepare() {
    setBuilding(true)
    try {
      const data = await buildIndex(job.jobId)
      onIndexReady(data)
    } catch {
      notify('채팅 준비 중 문제가 발생했습니다. 다시 시도해 주세요.')
    } finally {
      setBuilding(false)
    }
  }

  async function send(event) {
    event.preventDefault()
    const message = question.trim()
    if (!canAsk || !message) return
    setQuestion('')
    setConversation((items) => [...items, { role: 'user', message }])
    setSending(true)
    try {
      const { answer, sources } = await ask(job.jobId, message)
      setConversation((items) => [...items, { role: 'assistant', message: answer, sources }])
    } catch {
      setConversation((items) => [
        ...items,
        {
          role: 'assistant',
          message: '답변 생성 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.',
        },
      ])
    } finally {
      setSending(false)
    }
  }

  return (
    <aside id="insight" className="panel">
      <div className="section-head">
        <h2>
          <MessagesSquare />
          분석 어시스턴트
        </h2>
      </div>
      <button id="ragButton" onClick={prepare} disabled={job?.status !== 'completed' || ready || building}>
        {ready
          ? '채팅 준비 완료 · ' + Number(job.ragChunkCount || 0).toLocaleString('ko-KR') + '개 근거'
          : building
            ? '보고서 작성 및 채팅 준비 중…'
            : '분석 결과로 채팅 시작'}
      </button>
      <div id="chatMessages" ref={messages} role="log" aria-label="대화 내역">
        {!history.length && !showReport && !conversation.length && (
          <Message
            role="assistant"
            message="작업을 완료하고 채팅을 시작하면 평가액 산정 근거나 문서 출처를 확인할 수 있습니다."
          />
        )}
        {showReport && <Message role="assistant" message={job.initialReport} />}
        {[...history, ...conversation].map((message, i) => (
          <Message key={i} {...message} />
        ))}
        {sending && <Message role="assistant" message="분석 산출물에서 근거를 찾고 있습니다…" />}
      </div>
      <form id="chatForm" onSubmit={send}>
        <input
          id="chatInput"
          aria-label="질문 내용"
          type="text"
          placeholder="최종 가치평가액 산정 근거를 알려줘"
          disabled={!canAsk}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={4000}
        />
        <button className="primary" disabled={!canAsk} type="submit">
          <Send size={16} /> 질문
        </button>
      </form>
    </aside>
  )
}
