import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'

const STATUS_LABEL = { queued: '排队中', processing: '处理中', needs_retry: '待重试', completed: '已完成', failed: '失败' }

function toErrorMessage(error) { return error?.message || String(error) }
function formatTime(value) { if (!value) return '-'; return new Date(value).toLocaleString('zh-CN') }
function labelOf(value, mapping) { return mapping[value] || value || '-' }

function buildNotesFilename(recordingId) {
  const n = String(recordingId || '').replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 18)
  return `分析报告-${n || 'recording'}.md`
}

function looksPositiveItem(title = '', detail = '') {
  const merged = `${title} ${detail}`
  const hints = ['清晰', '扎实', '到位', '流畅', '明确', '良好', '较强', '优秀', '完整', '系统']
  return hints.some((token) => merged.includes(token))
}

function formatImprovementAction(item) {
  if (typeof item === 'string') return item
  if (!item || typeof item !== 'object') return ''
  const title = String(item.title || '').trim()
  const detail = String(item.detail || '').trim()
  if (title && detail) return `${title}：${detail}`
  return title || detail
}

function openQaDetailById(anchorId) {
  if (!anchorId) return
  const target = document.getElementById(anchorId)
  if (!target) return
  if (target.tagName === 'DETAILS') target.open = true
}

export default function ReportPage() {
  const [search] = useSearchParams()
  const defaultRecordingId = useMemo(() => search.get('recordingId') || '', [search])
  const [recordings, setRecordings] = useState([])
  const [recordingId, setRecordingId] = useState(defaultRecordingId)
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [showRawQa, setShowRawQa] = useState(false)

  const loadAssets = async () => {
    try {
      const res = await api.getCurrentAssets()
      setRecordings(res.recordings || [])
      if (!recordingId && res.recordings?.length) {
        const first = res.recordings.find((i) => i.has_report) || res.recordings[0]
        setRecordingId(first.asset_id)
      }
    } catch (e) {
      setError(`加载录屏列表失败：${toErrorMessage(e)}`)
    }
  }

  useEffect(() => { loadAssets() }, [])
  useEffect(() => {
    if (defaultRecordingId) setRecordingId(defaultRecordingId)
  }, [defaultRecordingId])

  const loadReport = async (id = recordingId) => {
    if (!id) return setError('请先选择录屏。')
    try {
      const payload = await api.getReport(id)
      setReport(payload)
      setNotice('报告加载成功。')
      setError('')
    } catch (e) {
      setError(`加载报告失败：${toErrorMessage(e)}`)
      setReport(null)
    }
  }

  const downloadNotes = async () => {
    const target = report?.recording_id || recordingId
    if (!target) return
    try {
      const markdown = await api.getReportNotes(target)
      const blob = new Blob([markdown], { type: 'text/markdown;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = buildNotesFilename(target)
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
      setNotice('Markdown 报告已下载。')
    } catch (e) {
      setError(`下载失败：${toErrorMessage(e)}`)
    }
  }

  const qaPairs = showRawQa ? (report?.qa_pairs_raw || report?.qa_pairs || []) : (report?.qa_pairs || [])

  useEffect(() => {
    const hash = window.location.hash || ''
    if (!hash.startsWith('#qa-')) return
    const anchorId = hash.slice(1)
    const timer = window.setTimeout(() => openQaDetailById(anchorId), 80)
    return () => window.clearTimeout(timer)
  }, [qaPairs])

  const highlights = (report?.feedback || []).filter((item) => looksPositiveItem(item?.title || '', item?.detail || ''))
  const weaknesses = [
    ...(report?.feedback || []).filter((item) => !looksPositiveItem(item?.title || '', item?.detail || '')),
    ...(report?.missing_points || []),
  ]

  return (
    <section className="stack report-page">
      <div className="hero compact">
        <h2>分析报告</h2>
        <p>一场录屏对应一份可追溯分析报告，支持目录跳转与问答折叠浏览。</p>
      </div>
      {error && <div className="card error">{error}</div>}
      {notice && <div className="card status">{notice}</div>}

      <article className="card">
        <h3>选择录屏</h3>
        <select value={recordingId} onChange={(e) => setRecordingId(e.target.value)} disabled={!recordings.length}>
          {!recordings.length ? <option value="">暂无录屏</option> : recordings.map((item) => <option key={item.asset_id} value={item.asset_id}>{item.file_name} / {labelOf(item.latest_job?.status, STATUS_LABEL)} / {formatTime(item.created_at)}</option>)}
        </select>
        <div className="inline-actions">
          <button onClick={() => loadReport(recordingId)}>加载报告</button>
          <button className="secondary" onClick={downloadNotes}>下载报告</button>
          {recordingId && <Link className="button-link secondary" to={`/mock?recordingId=${recordingId}`}>模型面试</Link>}
        </div>
      </article>

      {report && (
        <>
          <article className="card">
            <h3>报告摘要</h3>
            <p>{report.experience_digest || '-'}</p>
          </article>

          <article className="card">
            <div className="resource-header">
              <h3>面经问答</h3>
              <button className="secondary" onClick={() => setShowRawQa((v) => !v)}>{showRawQa ? '切换到润色后问答' : '切换到原始问答'}</button>
            </div>

            {!qaPairs.length ? <p className="muted">暂无问答。</p> : (
              <div className="qa-layout">
                <aside className="qa-toc">
                  <h4>目录导航</h4>
                  {qaPairs.map((qa) => {
                    const title = String(qa.question || '').trim()
                    return (
                      <a key={`toc-${qa.question_index}`} href={`#qa-${qa.question_index}`} onClick={() => openQaDetailById(`qa-${qa.question_index}`)}>
                        {`Q${qa.question_index} ${title.slice(0, 20)}${title.length > 20 ? '...' : ''}`}
                      </a>
                    )
                  })}
                </aside>

                <div className="qa-list">
                  {qaPairs.map((qa, idx) => (
                    <details key={`qa-${qa.question_index}`} id={`qa-${qa.question_index}`} className="qa-detail" defaultOpen={idx < 2}>
                      <summary>{`Q${qa.question_index} · ${String(qa.question || '').slice(0, 48)}${String(qa.question || '').length > 48 ? '...' : ''}`}</summary>
                      <div className="qa-block">
                        <p><strong>问题：</strong>{qa.question}</p>
                        <p><strong>回答：</strong>{qa.answer}</p>
                      </div>
                    </details>
                  ))}
                </div>
              </div>
            )}
          </article>

          <div className="grid two">
            <article className="card">
              <h3>表现亮点</h3>
              {!highlights.length ? <p className="muted">暂无。</p> : <ul>{highlights.map((i, idx) => <li key={`h-${idx}`}>{i.title}：{i.detail}</li>)}</ul>}
            </article>

            <article className="card">
              <h3>待改进点</h3>
              {!weaknesses.length ? <p className="muted">暂无。</p> : <ul>{weaknesses.map((i, idx) => <li key={`w-${idx}`}>{i.title}：{i.detail}</li>)}</ul>}
            </article>
          </div>

          <article className="card">
            <h3>改进动作</h3>
            <ul>{(report.improvement_actions || []).map((i, idx) => <li key={`a-${idx}`}>{formatImprovementAction(i)}</li>)}</ul>
          </article>
        </>
      )}
    </section>
  )
}
