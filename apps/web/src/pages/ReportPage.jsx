import { useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import ReportTrend from './ReportTrend.jsx'
import '../styles/report.css'

const STATUS_LABEL = { queued: '排队中', processing: '处理中', needs_retry: '待重试', failed: '分析失败' }
const CATEGORIES = { strength: '亮点', improvement: '待改进', observation: '观察', pending: '待核对' }

function ReportActions({ recordingId }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function downloadNotes() {
    setBusy(true)
    setError('')
    try {
      const markdown = await api.getReportNotes(recordingId)
      const url = URL.createObjectURL(new Blob([markdown], { type: 'text/markdown;charset=utf-8' }))
      const link = document.createElement('a')
      link.href = url
      link.download = `分析报告-${recordingId.slice(0, 18)}.md`
      link.click()
      URL.revokeObjectURL(url)
    } catch (error) {
      setError(`下载失败：${error.message}`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="report-actions">
      <button onClick={downloadNotes} disabled={busy}>
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2v10m-4-4 4 4 4-4M3 13v4h14v-4" /></svg>
        {busy ? '导出中…' : '导出 Markdown'}
      </button>
      <Link className="practice-link" to={`/mock?recordingId=${recordingId}`}>模拟面试
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 10h14m-6-6 6 6-6 6" /></svg>
      </Link>
      {error && <span role="alert">{error}</span>}
    </div>
  )
}

function ReviewItems({ items, recordingId }) {
  const [filter, setFilter] = useState('all')
  const pending = items.filter((item) => item.category === 'pending').length
  const filters = [
    ['all', '全部', items.length],
    ['cited', '有引用', items.length - pending],
    ['pending', '待核对', pending],
  ]
  const visible = items.filter(({ category }) => {
    if (filter === 'pending') return category === 'pending'
    if (filter === 'cited') return category !== 'pending'
    return true
  })
  return (
    <section className="feedback-list" id="feedback" tabIndex={-1}>
      <div className="review-head">
        <h3>复盘意见</h3>
        <div role="group" aria-label="按引用筛选">
          {filters.map(([key, label, count]) => (
            <button key={key} aria-pressed={key === filter} onClick={() => setFilter(key)}>
              {label} <span>{count}</span>
            </button>
          ))}
        </div>
      </div>
      {!visible.length && <p className="report-hint" role="status">
        {filter === 'pending' ? '没有待核对的意见。' : '暂无符合条件的意见，可直接核对问答。'}
      </p>}
      {visible.map((item, index) => {
        const { category, title, detail, question_index: questionIndex } = item
        const anchor = `qa-${questionIndex}-at-${item.start_sec}`
        return (
          <article key={index} className={`review-item ${category}`}>
            <div className="review-title">
              <span>{CATEGORIES[category]}</span>
              <h4>{title || detail}</h4>
            </div>
            {title && detail && <p>{detail}</p>}
            {category === 'pending' ? <small>未匹配到对应回答，请先核对录屏。</small> : (
              <Link to={{ hash: '#' + anchor, search: `?recordingId=${recordingId}` }} className="citation">
                <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M2 9v2m4-6v10m4-13v16m4-13v10m4-8v6"/></svg>
                Q{questionIndex} <time>{item.time_range}</time> 查看转写
              </Link>
            )}
          </article>
        )
      })}
    </section>
  )
}

function Transcript({ pair, activeHash }) {
  const sources = (pair.evidence || []).filter((row) => row.time_range)
  if (!sources.length) return <p className="report-hint">待核对 · 暂无可定位的转写片段</p>
  return (
    <div className="qa-transcript">
      <div>转写片段 <span>角色由程序推断</span></div>
      {sources.map((row) => (
        <div className="transcript-line" id={`qa-${pair.question_index}-at-${row.start_sec}`}
          aria-current={activeHash === `#qa-${pair.question_index}-at-${row.start_sec}` ? 'location' : undefined}
          key={row.anchor} tabIndex={-1}>
          <time>{row.time_range}</time>
          <strong className={row.speaker === 'interviewer' ? 'speaker-interviewer' : 'speaker-candidate'}>
            {row.speaker === 'interviewer' ? '面试官' : '候选人'}
          </strong>
          <p>{row.excerpt}</p>
          <a className="source-return" href="#feedback">返回复盘意见</a>
        </div>
      ))}
    </div>
  )
}

function revealQuestion(anchor) {
  const target = document.getElementById(anchor)
  if (!target) return
  const detail = target.closest('details')
  if (detail) detail.open = true
  target.focus({ preventScroll: true })
  target.scrollIntoView({ block: window.matchMedia('(max-width: 860px)').matches ? 'center' : 'nearest' })
}

function QuestionList({ report }) {
  const location = useLocation()
  // Evidence anchors refer to the organized transcript. Even a second click on
  // the same citation creates a navigation and must leave the raw view.
  const [rawVisit, setRawVisit] = useState(null)
  const showRaw = rawVisit === location.key
  const pairs = showRaw ? report.qa_pairs_raw : report.qa_pairs
  useEffect(() => {
    if (location.hash.startsWith('#qa-')) revealQuestion(location.hash.slice(1))
  }, [location.key, location.hash])

  return (
    <section className="questions" id="questions">
      <div className="review-head">
        <h3>问答对照</h3>
        {report.qa_pairs_raw?.length > 0 && (
          <div role="group" aria-label="问答版本">
            <button aria-pressed={!showRaw} onClick={() => setRawVisit(null)}>整理后</button>
            <button aria-pressed={showRaw} onClick={() => setRawVisit(location.key)}>原始问答</button>
          </div>
        )}
      </div>
      {!pairs?.length ? <p className="report-hint">暂无问答。</p> : (
        <>
          <select aria-label="按题号定位" value="" onChange={(event) => revealQuestion(event.target.value)}>
            <option value="" disabled>共 {pairs.length} 组问答，按题号定位</option>
            {pairs.map((pair) => (
              <option key={pair.question_index} value={`qa-${pair.question_index}`}>
                Q{pair.question_index}　{pair.question}
              </option>
            ))}
          </select>
          <div className="qa-list">
            {pairs.map((pair, index) => (
              <details key={pair.question_index} id={`qa-${pair.question_index}`} open={index === 0} tabIndex={-1}>
                <summary><span>Q{pair.question_index}</span>{pair.question}</summary>
                <p className="qa-answer">{pair.answer}</p>
                <Transcript pair={pair} activeHash={!showRaw && report.review.mode !== 'practice' ? location.hash : ''} />
              </details>
            ))}
          </div>
        </>
      )}
      <a className="return-link" href="#report-summary">返回复盘</a>
    </section>
  )
}

function ReportBody({ report }) {
  const { review, recording_id: recordingId } = report
  const practice = review.mode === 'practice'
  return (
    <div className="report-workspace">
      <div className="review-column">
        <section id="report-summary" className="report-summary">
          <h3>{practice ? '自查模式' : review.mode === 'legacy' ? '历史摘要 · 待核对' : '本场摘要'}</h3>
          <p>{review.summary || '暂无摘要，可直接查看问答。'}</p>
          <a className="jump-link" href="#questions">查看问答对照</a>
        </section>
        {!practice && <ReviewItems items={review.items} recordingId={recordingId} />}
        {review.actions.length > 0 && (
          <section className="review-actions">
            <h3>{practice ? '自查练习' : '下一次怎么答'}</h3>
            <ol>{review.actions.map((action, index) => <li key={index}>{action}</li>)}</ol>
          </section>
        )}
        <p className="report-hint">时间段用于核对转写，不代表评价已经证实。</p>
      </div>
      <QuestionList report={report} />
    </div>
  )
}

export default function ReportPage() {
  const [search, setSearch] = useSearchParams()
  const [recordings, setRecordings] = useState(null)
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const requestedId = search.get('recordingId')
  const selected = requestedId ? recordings?.find((item) => item.asset_id === requestedId)
    : recordings?.find((item) => item.has_report) || recordings?.[0]
  const recordingId = selected?.asset_id
  const ready = selected?.has_report
  const visible = report && report.recording_id === recordingId && ready

  useEffect(() => {
    let current = true
    api.getCurrentAssets().then((payload) => {
      if (current) setRecordings(payload.recordings || [])
    }).catch((error) => {
      if (current) setError(`录屏列表加载失败：${error.message}`)
    })
    return () => { current = false }
  }, [reload])

  useEffect(() => {
    setError('')
    if (!ready) return
    let current = true
    api.getReport(recordingId).then((payload) => {
      if (!current) return
      if (payload.recording_id !== recordingId || !payload.review) throw new Error('报告内容不完整，请检查分析服务。')
      setReport(payload)
    }).catch((error) => {
      if (current) setError(`报告加载失败：${error.message}`)
    })
    return () => { current = false }
  }, [recordingId, ready])

  function refresh() {
    setError('')
    setReport(null)
    setRecordings(null)
    setReload((value) => value + 1)
  }

  return (
    <section className="report-page">
      <header className="report-header">
        <h2>分析报告</h2>
        {recordings?.length > 0 && (
          <select aria-label="选择录屏" value={recordingId || ''} onChange={(event) => setSearch({ recordingId: event.target.value })}>
            {!selected && <option value="">选择录屏</option>}
            {recordings.map((item) => (
              <option key={item.asset_id} value={item.asset_id}>
                {item.file_name}　{item.created_at && new Date(item.created_at).toLocaleDateString('zh-CN')}
              </option>
            ))}
          </select>
        )}
        {visible && <ReportActions recordingId={recordingId} key={recordingId} />}
      </header>
      {error ? <div className="report-message" role="alert">{error}<button onClick={refresh}>重试</button></div>
        : !recordings ? <p role="status">正在读取录屏列表…</p>
        : !selected ? <div className="report-message">
          {requestedId ? '当前列表没有这条录屏，请重新选择。' : '上传一段面试录屏，分析完成后就能在这里查看报告。'}
          <Link to="/">前往资源管理</Link>
        </div>
        : !ready ? <div className="report-message">
          {STATUS_LABEL[selected.latest_job?.status] || '报告尚未生成'}
          <Link to="/tasks">查看任务</Link><button onClick={refresh}>刷新状态</button>
        </div>
        : visible ? <div key={recordingId}>
          <ReportTrend recordings={recordings} selected={selected} report={report} />
          <ReportBody report={report} />
        </div> : <p role="status">正在读取分析报告…</p>}
    </section>
  )
}
