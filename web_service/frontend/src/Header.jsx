import { useState } from 'react'
import { CodeXml, Menu, X } from 'lucide-react'
import './base.css'

export function Header({ developer = false }) {
  const [open, setOpen] = useState(false)
  return (
    <header className="topbar" onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}>
      <div className="container">
        <a className="brand" href="/">
          <span aria-hidden="true">S</span>
          성현회계법인
          <small>{developer ? 'Developer Cost Observatory' : 'Collateral Intelligence Suite'}</small>
        </a>
        <button
          className="menu"
          aria-label="메뉴"
          aria-expanded={open}
          aria-controls="navigation"
          onClick={() => setOpen(!open)}
        >
          {open ? <X /> : <Menu />}
        </button>
        <nav id="navigation" className={open ? 'open' : ''} onClick={() => setOpen(false)}>
          {developer ? (
            <>
              <a href="/">사용자 화면</a>
              <a href="#developerDashboard">비용 추적</a>
            </>
          ) : (
            <>
              <a href="#automation">자동화</a>
              <a href="#report">결과 리포트</a>
              <a href="#dashboard">작업 현황</a>
              <a href="/developer">
                <CodeXml size={16} />
                개발자
              </a>
            </>
          )}
        </nav>
      </div>
    </header>
  )
}
