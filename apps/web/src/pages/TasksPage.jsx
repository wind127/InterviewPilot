import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'

const STATUS_LABEL = {
  queued: '排队中',
  processing: '处理中',
  needs_retry: '待重试',
  completed: '已完成',
  failed: '失败',
}

const STAGE_LABEL = {
  upload: '上传',
  transcribe: '转写',
  structure: '问答切分',
  synthesize: '报告生成',
  link: '关联整理',
  mock_seed: '模拟题生成',
  resume_parse: '简历解析',
  question_parse: '知识库解析',
  mock_prepare: '模拟题准备',
  mock_cache_lookup: '缓存检索',
  mock_generate: '模拟题生成',
  mock_store: '结果入库',
  mock_cache_hit: '命中缓存',
}

const STAGE_ORDER = ['upload', 'transcribe', 'structure', 'synthesize', 'link', 'mock_seed']
const RESUME_STAGE_ORDER = ['resume_parse']
const ACTIVE_STATUSES = new Set(['queued', 'processing', 'needs_retry'])

const RESUME_STATUS_TO_JOB = {
  '待解析': 'processing',
  pending: 'processing',
  '已解析': 'completed',
  parsed: 'completed',
  completed: 'completed',
  '解析失败': 'failed',
  failed: 'failed',
}

const QUESTION_STATUS_TO_JOB = {
  '待解析': 'processing',
  pending: 'processing',
  '已解析': 'completed',
  parsed: 'completed',
  completed: 'completed',
  '解析失败': 'failed',
  failed: 'failed',
}

function toErrorMessage(error) { return error?.message || String(error) }
function labelOf(value, mapping) { return mapping[value] || value || '-' }
function formatTime(value) { if (!value) return '-'; return new Date(value).toLocaleString('zh-CN') }
function formatMs(value) {
  const ms = Number(value)
  if (!Number.isFinite(ms) || ms < 0) return '-'
  if (ms < 1000) return `${ms} ms`
  return `${(ms / 1000).toFixed(1)} 秒`
}
function formatEta(seconds) {
  if (seconds === null || seconds === undefined) return '-'
  const total = Number(seconds)
  if (!Number.isFinite(total)) return '-'
  if (total <= 0) return '已完成'
  if (total < 60) return `${Math.round(total)} 秒`
  const mins = Math.floor(total / 60)
  const secs = Math.round(total % 60)
  if (mins < 60) return `${mins} 分 ${secs} 秒`
  const hours = Math.floor(mins / 60)
  return `${hours} 小时 ${mins % 60} 分`
}

function compactExecutorToken(token) {
  const raw = String(token || '').trim()
  if (!raw) return ''

  let normalized = raw
  const aliasMap = [
    ['cloud-openai-compatible', '云端OpenAI兼容'],
    ['local-faster-whisper', '本地Faster-Whisper'],
    ['local-fs', '本地文件'],
    ['llm-cloud', '云端LLM'],
    ['rule-linker', '规则关联器'],
    ['rule-mock-seed', '规则出题器'],
    ['resume-parser', '简历解析器'],
    ['question-parser', '知识库解析器'],
    ['session-cache', '会话缓存'],
    ['llm-or-fallback', 'LLM/回退出题'],
    ['local-db', '本地数据库'],
  ]
  aliasMap.forEach(([from, to]) => {
    if (normalized.includes(from)) normalized = normalized.replace(from, to)
  })
  if (normalized.startsWith('llm-qa-structurer:')) {
    normalized = normalized.replace('llm-qa-structurer:', '问答切分器:')
  }
  return normalized
}

function formatExecutor(rawBackend) {
  const raw = String(rawBackend || '').trim()
  if (!raw) return '-'
  const tokens = raw.split('|').map((item) => item.trim()).filter(Boolean)
  if (!tokens.length) return '-'

  const grouped = []
  tokens.forEach((token) => {
    const prev = grouped[grouped.length - 1]
    if (prev && prev.token === token) prev.count += 1
    else grouped.push({ token, count: 1 })
  })

  const visible = grouped.slice(0, 2).map((item) => {
    const name = compactExecutorToken(item.token)
    return item.count > 1 ? `${name} ×${item.count}` : name
  })
  const hiddenCalls = grouped.slice(2).reduce((sum, item) => sum + item.count, 0)
  if (hiddenCalls > 0) visible.push(`其余${hiddenCalls}次`)
  return visible.join(' / ')
}

function buildTasks(assets) {
  const recordings = (assets?.recordings || [])
    .filter((item) => item.latest_job)
    .map((item) => ({
      ...item.latest_job,
      task_type: 'recording',
      recording_id: item.asset_id,
      source_name: item.file_name,
      created_at: item.latest_job.created_at || item.created_at,
    }))

  const resumes = (assets?.resumes || []).map((item) => {
    const status = RESUME_STATUS_TO_JOB[item.parse_status] || 'completed'
    const progressPercent = status === 'processing' ? 70 : 100
    const etaSeconds = status === 'processing' ? 30 : 0
    return {
      job_id: `resume:${item.asset_id}`,
      task_type: 'resume',
      status,
      current_stage: 'resume_parse',
      created_at: item.created_at,
      progress_percent: progressPercent,
      eta_seconds: etaSeconds,
      source_name: item.file_name,
      resume_asset_id: item.asset_id,
      synthetic_detail: {
        stage_details: {
          resume_parse: {
            backend: 'resume-parser',
            duration_ms: status === 'completed' ? 1200 : 0,
          },
        },
      },
    }
  })

  const questionAssets = (assets?.question_assets || []).map((item) => {
    const status = QUESTION_STATUS_TO_JOB[item.parse_status] || 'completed'
    const progressPercent = status === 'processing' ? 75 : 100
    const etaSeconds = status === 'processing' ? 20 : 0
    return {
      job_id: `question:${item.asset_id}`,
      task_type: 'question_asset',
      status,
      current_stage: 'question_parse',
      created_at: item.created_at,
      progress_percent: progressPercent,
      eta_seconds: etaSeconds,
      source_name: `${item.file_name}（${item.question_count}条）`,
      question_asset_id: item.asset_id,
      synthetic_detail: {
        stage_details: {
          question_parse: {
            backend: 'question-parser',
            duration_ms: status === 'completed' ? 800 : 0,
          },
        },
      },
    }
  })

  const mockTasks = (assets?.mock_tasks || []).map((item) => ({
    job_id: `mock:${item.task_id}`,
    task_type: 'mock_generate',
    status: item.status,
    current_stage: item.current_stage,
    created_at: item.created_at,
    progress_percent: item.progress_percent ?? 0,
    eta_seconds: item.eta_seconds,
    source_name: item.title || `模拟题任务 ${item.task_id}`,
    mock_task_id: item.task_id,
    synthetic_detail: { stage_details: item.stage_details || {} },
  }))

  return [...recordings, ...resumes, ...questionAssets, ...mockTasks]
    .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
}

export default function TasksPage() {
  const [taskRows, setTaskRows] = useState([])
  const [selectedTaskId, setSelectedTaskId] = useState('')
  const [taskDetail, setTaskDetail] = useState(null)
  const [error, setError] = useState('')

  const currentTasks = useMemo(() => taskRows.filter((item) => ACTIVE_STATUSES.has(item.status)), [taskRows])
  const historyTasks = useMemo(() => taskRows.filter((item) => !ACTIVE_STATUSES.has(item.status)), [taskRows])

  const selectedTaskSummary = useMemo(
    () => taskRows.find((item) => item.job_id === selectedTaskId) || null,
    [taskRows, selectedTaskId],
  )

  const selectedStatus = taskDetail?.status || selectedTaskSummary?.status || ''
  const selectedStage = taskDetail?.current_stage || selectedTaskSummary?.current_stage || ''
  const selectedProgress = taskDetail?.progress_percent ?? selectedTaskSummary?.progress_percent ?? null
  const selectedEta = taskDetail?.eta_seconds ?? selectedTaskSummary?.eta_seconds ?? null

  const stageRows = useMemo(() => {
    const details = taskDetail?.stage_details || {}
    const stageOrder = selectedTaskSummary?.task_type === 'resume'
      ? RESUME_STAGE_ORDER
      : selectedTaskSummary?.task_type === 'question_asset'
        ? ['question_parse']
        : selectedTaskSummary?.task_type === 'mock_generate'
          ? ['mock_prepare', 'mock_cache_lookup', 'mock_generate', 'mock_store', 'mock_cache_hit']
          : STAGE_ORDER
    return stageOrder.map((stage) => {
      const detail = details?.[stage] || null
      const done = selectedStatus === 'completed' ? true : Boolean(detail)
      const current = selectedStatus !== 'completed' && selectedStage === stage
      return {
        stage,
        label: labelOf(stage, STAGE_LABEL),
        state: done ? 'done' : current ? 'current' : 'pending',
        detail,
      }
    })
  }, [taskDetail, selectedStatus, selectedStage, selectedTaskSummary])

  const loadTaskList = useCallback(async () => {
    try {
      const assets = await api.getCurrentAssets()
      const rows = buildTasks(assets)
      setTaskRows(rows)
      setError('')

      const exists = rows.some((item) => item.job_id === selectedTaskId)
      if (!exists) {
        const preferred = rows.find((item) => ACTIVE_STATUSES.has(item.status)) || rows[0]
        setSelectedTaskId(preferred?.job_id || '')
      }
    } catch (e) {
      setError(`任务列表加载失败：${toErrorMessage(e)}`)
    }
  }, [selectedTaskId])

  const loadTaskDetail = useCallback(async (jobId) => {
    if (!jobId) {
      setTaskDetail(null)
      return
    }

    const summary = taskRows.find((item) => item.job_id === jobId)
    if (summary?.task_type === 'resume' || summary?.task_type === 'question_asset' || summary?.task_type === 'mock_generate') {
      setTaskDetail({
        job_id: summary.job_id,
        status: summary.status,
        current_stage: summary.current_stage,
        progress_percent: summary.progress_percent,
        eta_seconds: summary.eta_seconds,
        stage_details: summary.synthetic_detail?.stage_details || {},
      })
      setError('')
      return
    }

    try {
      const payload = await api.getJob(jobId)
      setTaskDetail(payload)
      setError('')
    } catch (e) {
      setError(`任务详情加载失败：${toErrorMessage(e)}`)
    }
  }, [taskRows])

  useEffect(() => {
    loadTaskList()
    const timer = setInterval(loadTaskList, 5000)
    return () => clearInterval(timer)
  }, [loadTaskList])

  useEffect(() => {
    if (!selectedTaskId) {
      setTaskDetail(null)
      return
    }
    loadTaskDetail(selectedTaskId)
    const timer = setInterval(() => loadTaskDetail(selectedTaskId), 5000)
    return () => clearInterval(timer)
  }, [selectedTaskId, loadTaskDetail])

  return (
    <section className="stack task-page">
      <div className="hero compact">
        <h2>任务中心</h2>
        <p>统一查看录屏分析、简历解析、知识库解析与模拟题生成任务，并在下方查看所选任务详情。</p>
      </div>
      {error && <div className="card error">{error}</div>}

      <div className="task-page-grid">
        <article className="card task-list-column">
          <div className="resource-header">
            <h3>任务列表</h3>
            <button className="secondary task-refresh" onClick={loadTaskList}>刷新</button>
          </div>

          <div className="task-group">
            <p className="task-group-title">执行中</p>
            {!currentTasks.length ? <p className="muted">暂无执行中的任务</p> : currentTasks.map((item) => (
              <button
                key={item.job_id}
                type="button"
                className={`task-item ${selectedTaskId === item.job_id ? 'active' : ''}`}
                onClick={() => setSelectedTaskId(item.job_id)}
              >
                <span className="task-row-main" title={item.source_name}>
                  <span className="live-dot" aria-hidden="true" />
                  <span className="task-row-name-text">{item.source_name}</span>
                </span>
                <span className="task-row-meta">{item.task_type === 'resume' ? '简历解析任务' : item.task_type === 'question_asset' ? '知识库解析任务' : item.task_type === 'mock_generate' ? '模拟题生成任务' : '录屏分析任务'} · {labelOf(item.current_stage, STAGE_LABEL)}</span>
                <span className="task-row-time">{formatTime(item.created_at)}</span>
              </button>
            ))}
          </div>

          <div className="task-group">
            <p className="task-group-title">历史任务</p>
            {!historyTasks.length ? <p className="muted">暂无历史任务</p> : historyTasks.map((item) => (
              <button
                key={item.job_id}
                type="button"
                className={`task-item ${selectedTaskId === item.job_id ? 'active' : ''}`}
                onClick={() => setSelectedTaskId(item.job_id)}
              >
                <span className="task-row-main" title={item.source_name}>
                  <span className="task-row-name-text">{item.source_name}</span>
                </span>
                <span className="task-row-meta">{item.task_type === 'resume' ? '简历解析任务' : item.task_type === 'question_asset' ? '知识库解析任务' : item.task_type === 'mock_generate' ? '模拟题生成任务' : '录屏分析任务'} · {labelOf(item.status, STATUS_LABEL)}</span>
                <span className="task-row-time">{formatTime(item.created_at)}</span>
              </button>
            ))}
          </div>
        </article>

        <article className="card task-observer-board">
          <div className="resource-header">
            <h3>任务详情</h3>
            <div className="inline-actions task-observer-actions">
              <button type="button" className="secondary task-refresh" onClick={() => loadTaskDetail(selectedTaskSummary?.job_id || '')}>刷新任务详情</button>
              {selectedTaskSummary?.task_type === 'recording' ? <Link className="button-link secondary task-refresh" to={`/reports?recordingId=${selectedTaskSummary.recording_id}`}>查看该任务报告</Link> : null}
            </div>
          </div>

          {!selectedTaskSummary ? <p className="muted">暂无可观测任务。</p> : (
            <>
              <div className="task-observer-summary">
                <div className="task-kpi">
                  <span className="task-kpi-label">来源</span>
                  <span className="task-kpi-value" title={selectedTaskSummary.source_name}>{selectedTaskSummary.source_name}</span>
                </div>
                <div className="task-kpi">
                  <span className="task-kpi-label">类型</span>
                  <span className="task-kpi-value">{selectedTaskSummary.task_type === 'resume' ? '简历解析' : selectedTaskSummary.task_type === 'question_asset' ? '知识库解析' : selectedTaskSummary.task_type === 'mock_generate' ? '模拟题生成' : '录屏分析'}</span>
                </div>
                <div className="task-kpi">
                  <span className="task-kpi-label">状态</span>
                  <span className="task-kpi-value">{labelOf(selectedStatus, STATUS_LABEL)}</span>
                </div>
                <div className="task-kpi">
                  <span className="task-kpi-label">阶段</span>
                  <span className="task-kpi-value">{labelOf(selectedStage, STAGE_LABEL)}</span>
                </div>
                <div className="task-kpi">
                  <span className="task-kpi-label">进度</span>
                  <span className="task-kpi-value">{selectedProgress === null ? '-' : `${selectedProgress}%`}</span>
                </div>
                <div className="task-kpi">
                  <span className="task-kpi-label">预计剩余</span>
                  <span className="task-kpi-value">{formatEta(selectedEta)}</span>
                </div>
              </div>

              <div className="task-stage-grid">
                {stageRows.map((row) => (
                  <div key={row.stage} className={`task-stage-item ${row.state}`}>
                    <div className="task-stage-head">
                      <p className="task-stage-title">{row.label}</p>
                      <span className="task-stage-state">{row.state === 'done' ? '已完成' : row.state === 'current' ? '执行中' : '未开始'}</span>
                    </div>
                    <p className="task-stage-meta">耗时：{formatMs(row.detail?.duration_ms)}</p>
                    <p className="task-stage-meta task-stage-executor" title={row.detail?.backend || ''}>执行器：{formatExecutor(row.detail?.backend)}</p>
                  </div>
                ))}
              </div>
            </>
          )}
        </article>
      </div>
    </section>
  )
}
