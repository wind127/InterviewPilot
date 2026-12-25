import { useEffect, useState } from 'react'
import { NavLink, Route, Routes } from 'react-router-dom'
import UploadPage from './pages/UploadPage'
import ReportPage from './pages/ReportPage'
import MockInterviewPage from './pages/MockInterviewPage'
import TasksPage from './pages/TasksPage'

const navItems = [
  { to: '/', label: '资源管理' },
  { to: '/reports', label: '分析报告' },
  { to: '/mock', label: '模拟面试' },
  { to: '/tasks', label: '任务中心' },
]

const BACK_TO_TOP_THRESHOLD = 260

export default function App() {
  const [showBackToTop, setShowBackToTop] = useState(false)

  useEffect(() => {
    const onScroll = () => setShowBackToTop(window.scrollY > BACK_TO_TOP_THRESHOLD)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  const backToTop = () => window.scrollTo({ top: 0, behavior: 'smooth' })

  return (
    <div className="app-shell">
      <aside className="left-nav">
        <div className="left-nav-head">
          <div className="brand-block">
            <h1>InterviewPilot</h1>
            <p className="subtitle">简历 + 录屏 + 上下文 + 模拟面试</p>
          </div>
          <nav aria-label="主导航">
            {navItems.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.to === '/'} className="nav-link">
                {item.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </aside>

      <main className="main-panel">
        <Routes>
          <Route path="/" element={<UploadPage />} />
          <Route path="/reports" element={<ReportPage />} />
          <Route path="/mock" element={<MockInterviewPage />} />
          <Route path="/tasks" element={<TasksPage />} />
        </Routes>
      </main>

      <button
        type="button"
        className={`back-to-top ${showBackToTop ? 'visible' : ''}`}
        onClick={backToTop}
        aria-label="回到顶部"
      >
        ↑ 回到顶部
      </button>
    </div>
  )
}
