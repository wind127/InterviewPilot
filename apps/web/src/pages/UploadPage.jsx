import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'

// 任务状态与阶段中文映射，保持与后端 stage 枚举一致。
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
}

const RESUME_STATUS_LABEL = {
  pending: '待解析',
  parsed: '已解析',
  completed: '已解析',
  failed: '解析失败',
  '已解析': '已解析',
  '待解析': '待解析',
  '解析失败': '解析失败',
}

const t = {
  pageTitle: '资源管理',
  pageDesc: '上传简历、录屏与知识库，自动提炼用户背景并驱动后续模拟面试。',
  noContext: '暂无用户背景信息，请先上传简历或录屏。',
}

function formatTime(value) {
  if (!value) return '-'
  return new Date(value).toLocaleString('zh-CN')
}

function formatBytes(sizeBytes) {
  const value = Number(sizeBytes || 0)
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / (1024 * 1024)).toFixed(1)} MB`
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
  const restMin = mins % 60
  return `${hours} 小时 ${restMin} 分`
}

function toErrorMessage(error) {
  return error?.message || String(error)
}

function labelOf(value, mapping) {
  return mapping[value] || value || '-'
}

function resumeStatusLabel(status) {
  return RESUME_STATUS_LABEL[status] || status || '-'
}

function statusTone(status) {
  if (['completed', 'parsed', '已解析'].includes(status)) return 'completed'
  if (['queued', 'processing', 'needs_retry', 'pending', '待解析'].includes(status)) return 'processing'
  if (['failed', '解析失败'].includes(status)) return 'failed'
  return 'neutral'
}

function UploadDropzoneCard({ title, badge, accept, file, onSelect, onUpload, uploading, buttonLabel, hint }) {
  const [dragging, setDragging] = useState(false)

  const handleDrop = (event) => {
    event.preventDefault()
    setDragging(false)
    const dropped = event.dataTransfer?.files?.[0] || null
    if (dropped) onSelect(dropped)
  }

  return (
    <article className="card upload-card">
      <div className="upload-card-head">
        <h3>{title}</h3>
        <span className="format-badge">{badge}</span>
      </div>
      <label
        className={`upload-dropzone ${file ? 'has-file' : ''} ${dragging ? 'drag-over' : ''}`}
        onDragOver={(event) => {
          event.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
      >
        <input
          className="upload-input-hidden"
          type="file"
          accept={accept}
          onChange={(e) => onSelect(e.target.files?.[0] || null)}
        />
        <span className="upload-dropzone-title">{file ? file.name : '点击选择文件或拖拽至此'}</span>
        <span className="upload-dropzone-meta">
          {file ? `${formatBytes(file.size)} · 已就绪` : hint}
        </span>
      </label>
      <div className="upload-card-footer">
        <span className="subtitle">当前文件：{file?.name || '未选择'}</span>
        <button type="button" onClick={onUpload} disabled={!file || uploading}>
          {uploading ? '上传中...' : buttonLabel}
        </button>
      </div>
    </article>
  )
}

export default function UploadPage() {
  const [resumeFile, setResumeFile] = useState(null)
  const [recordingFile, setRecordingFile] = useState(null)
  const [questionFile, setQuestionFile] = useState(null)
  const [assets, setAssets] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [uploadingResume, setUploadingResume] = useState(false)
  const [uploadingRecording, setUploadingRecording] = useState(false)
  const [uploadingQuestionFile, setUploadingQuestionFile] = useState(false)
  const [deletingResumeId, setDeletingResumeId] = useState('')
  const [deletingRecordingId, setDeletingRecordingId] = useState('')
  const [deletingQuestionAssetId, setDeletingQuestionAssetId] = useState('')

  const recordings = assets?.recordings || []
  const resumes = assets?.resumes || []
  const questionAssets = assets?.question_assets || []
  const context = assets?.context || null

  const hasRunningJobs = useMemo(() => recordings.some((item) => {
    const status = item.latest_job?.status
    return ['queued', 'processing', 'needs_retry'].includes(status)
  }), [recordings])

  const loadAssets = async (successNotice = '') => {
    try {
      const res = await api.getCurrentAssets()
      setAssets(res)
      if (successNotice) setNotice(successNotice)
    } catch (e) {
      setError(`加载资源失败：${toErrorMessage(e)}`)
    }
  }

  useEffect(() => {
    loadAssets()
  }, [])

  useEffect(() => {
    if (!hasRunningJobs) return
    const timer = setInterval(() => loadAssets(), 3500)
    return () => clearInterval(timer)
  }, [hasRunningJobs])

  const onUploadResume = async () => {
    if (!resumeFile) return setError('请先选择 PDF 简历文件。')
    setUploadingResume(true)
    setError('')
    setNotice('')
    try {
      await api.uploadResume(resumeFile)
      setResumeFile(null)
      await loadAssets('简历上传成功。')
    } catch (e) {
      setError(`简历上传失败：${toErrorMessage(e)}`)
    } finally {
      setUploadingResume(false)
    }
  }

  const onUploadRecording = async () => {
    if (!recordingFile) return setError('请先选择 MP4 录屏文件。')
    setUploadingRecording(true)
    setError('')
    setNotice('')
    try {
      await api.uploadRecording(recordingFile)
      setRecordingFile(null)
      await loadAssets('录屏上传成功，已启动分析任务。')
    } catch (e) {
      setError(`录屏上传失败：${toErrorMessage(e)}`)
    } finally {
      setUploadingRecording(false)
    }
  }

  const onUploadQuestionAsset = async () => {
    if (!questionFile) return setError('请先选择 TXT 或 MD 知识库文件。')
    setUploadingQuestionFile(true)
    setError('')
    setNotice('')
    try {
      const res = await api.uploadQuestionAsset(questionFile)
      setQuestionFile(null)
      await loadAssets(`知识库上传成功，共提取 ${res.question_count} 条内容。`)
    } catch (e) {
      setError(`知识库上传失败：${toErrorMessage(e)}`)
    } finally {
      setUploadingQuestionFile(false)
    }
  }

  const onDeleteResume = async (assetId) => {
    if (!window.confirm('确认删除这份简历吗？')) return
    setDeletingResumeId(assetId)
    try {
      await api.deleteResume(assetId)
      await loadAssets('简历已删除。')
    } catch (e) {
      setError(`删除简历失败：${toErrorMessage(e)}`)
    } finally {
      setDeletingResumeId('')
    }
  }

  const onDeleteRecording = async (assetId) => {
    if (!window.confirm('确认删除录屏吗？关联结果会一并删除。')) return
    setDeletingRecordingId(assetId)
    try {
      await api.deleteRecording(assetId)
      await loadAssets('录屏已删除。')
    } catch (e) {
      setError(`删除录屏失败：${toErrorMessage(e)}`)
    } finally {
      setDeletingRecordingId('')
    }
  }

  const onDeleteQuestionAsset = async (assetId) => {
    if (!window.confirm('确认删除这份知识库吗？')) return
    setDeletingQuestionAssetId(assetId)
    try {
      await api.deleteQuestionAsset(assetId)
      await loadAssets('知识库已删除。')
    } catch (e) {
      setError(`删除知识库失败：${toErrorMessage(e)}`)
    } finally {
      setDeletingQuestionAssetId('')
    }
  }

  return (
    <section className="stack">
      <div className="hero compact">
        <h2>{t.pageTitle}</h2>
        <p>{t.pageDesc}</p>
      </div>

      {error && <div className="card error">{error}</div>}
      {notice && <div className="card status">{notice}</div>}

      <article className="card">
        <h3>用户背景</h3>
        {!context ? <p className="muted">{t.noContext}</p> : (
          <div className="context-grid">
            <div className="context-cell">
              <p className="context-title">专业背景</p>
              <p className="context-body">{context.professional_background || '-'}</p>
            </div>
            <div className="context-cell">
              <p className="context-title">项目背景</p>
              <p className="context-body">{context.project_background || '-'}</p>
            </div>
            <div className="context-cell">
              <p className="context-title">核心能力</p>
              {(context.topic_tags || []).length > 0 ? (
                <div className="tag-list">
                  {context.topic_tags.map((tag) => <span key={tag} className="tag-chip">{tag}</span>)}
                </div>
              ) : <p className="context-body">-</p>}
            </div>
          </div>
        )}
      </article>

      <div className="upload-grid">
        <UploadDropzoneCard
          title="上传简历（PDF）"
          badge="PDF"
          accept=".pdf"
          file={resumeFile}
          onSelect={setResumeFile}
          onUpload={onUploadResume}
          uploading={uploadingResume}
          buttonLabel="上传简历"
          hint="支持 PDF 格式，自动解析专业与项目背景"
        />

        <UploadDropzoneCard
          title="上传录屏（MP4）"
          badge="MP4"
          accept=".mp4"
          file={recordingFile}
          onSelect={setRecordingFile}
          onUpload={onUploadRecording}
          uploading={uploadingRecording}
          buttonLabel="上传录屏"
          hint="支持 MP4 录屏，本地转写并切分时间戳问答"
        />

        <UploadDropzoneCard
          title="上传知识库（TXT/MD）"
          badge="TXT / MD"
          accept=".txt,.md,text/plain,text/markdown"
          file={questionFile}
          onSelect={setQuestionFile}
          onUpload={onUploadQuestionAsset}
          uploading={uploadingQuestionFile}
          buttonLabel="上传知识库"
          hint="支持题库与复盘笔记，作为模拟面试参考"
        />
      </div>

      <article className="card">
        <div className="section-card-head">
          <h3>简历</h3>
          <span className="count-pill">{resumes.length} 份</span>
        </div>
        {resumes.length === 0 ? <p className="muted">暂无简历。</p> : (
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>文件名</th>
                  <th>状态</th>
                  <th>时间</th>
                  <th className="cell-action">操作</th>
                </tr>
              </thead>
              <tbody>
                {resumes.map((item) => (
                  <tr key={item.asset_id}>
                    <td className="cell-name">{item.file_name}</td>
                    <td>
                      <span className={`status-pill ${statusTone(item.parse_status)}`}>
                        {resumeStatusLabel(item.parse_status)}
                      </span>
                    </td>
                    <td className="cell-num">{formatTime(item.created_at)}</td>
                    <td className="cell-action">
                      <button
                        type="button"
                        className="danger-ghost"
                        onClick={() => onDeleteResume(item.asset_id)}
                        disabled={deletingResumeId === item.asset_id}
                      >
                        {deletingResumeId === item.asset_id ? '删除中...' : '删除'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </article>

      <article className="card">
        <div className="section-card-head">
          <h3>知识库</h3>
          <span className="count-pill">{questionAssets.length} 份</span>
        </div>
        {questionAssets.length === 0 ? <p className="muted">暂无知识库。</p> : (
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>文件名</th>
                  <th>状态</th>
                  <th>条目数</th>
                  <th>时间</th>
                  <th className="cell-action">操作</th>
                </tr>
              </thead>
              <tbody>
                {questionAssets.map((item) => (
                  <tr key={item.asset_id}>
                    <td className="cell-name">{item.file_name}</td>
                    <td>
                      <span className={`status-pill ${statusTone(item.parse_status)}`}>
                        {item.parse_status}
                      </span>
                    </td>
                    <td className="cell-num" data-mobile-label="条目：">{item.question_count}</td>
                    <td className="cell-num">{formatTime(item.created_at)}</td>
                    <td className="cell-action">
                      <button
                        type="button"
                        className="danger-ghost"
                        onClick={() => onDeleteQuestionAsset(item.asset_id)}
                        disabled={deletingQuestionAssetId === item.asset_id}
                      >
                        {deletingQuestionAssetId === item.asset_id ? '删除中...' : '删除'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </article>

      <article className="card">
        <div className="section-card-head">
          <h3>录屏</h3>
          <span className="count-pill">{recordings.length} 条</span>
        </div>
        {recordings.length === 0 ? <p className="muted">暂无录屏。</p> : (
          <div className="recording-list">
            {recordings.map((item) => {
              const latestJob = item.latest_job
              const progress = latestJob?.progress_percent || 0
              const ready = item.has_report || latestJob?.status === 'completed'
              const tone = statusTone(latestJob?.status)
              return (
                <div key={item.asset_id} className="recording-item">
                  <div className="recording-head">
                    <div className="recording-title-group">
                      <p className="recording-name">{item.file_name}</p>
                      {latestJob && (
                        <span className={`status-pill ${tone}`}>
                          {tone === 'processing' && <span className="live-dot" aria-hidden="true" />}
                          {labelOf(latestJob.status, STATUS_LABEL)}
                        </span>
                      )}
                    </div>
                    <p className="recording-meta-right">{formatBytes(item.size_bytes)} · {formatTime(item.created_at)}</p>
                  </div>
                  {latestJob ? (
                    <>
                      <div className="recording-stats">
                        <span>状态：<strong>{labelOf(latestJob.status, STATUS_LABEL)}</strong></span>
                        <span>阶段：<strong>{labelOf(latestJob.current_stage, STAGE_LABEL)}</strong></span>
                        <span>进度：<strong>{progress}%</strong></span>
                        <span>预计剩余：<strong>{formatEta(latestJob.eta_seconds)}</strong></span>
                      </div>
                      <div className="progress-track">
                        <div className={`progress-fill ${ready ? 'completed' : ''}`} style={{ width: `${progress}%` }} />
                      </div>
                    </>
                  ) : <p className="subtitle">尚未启动分析任务</p>}
                  <div className="inline-actions recording-actions">
                    <div className="recording-actions-primary">
                      {ready ? (
                        <>
                          <Link className="button-link" to={`/reports?recordingId=${item.asset_id}`}>查看分析报告</Link>
                          <Link className="button-link secondary" to={`/mock?recordingId=${item.asset_id}`}>基于该录屏开始模拟面试</Link>
                        </>
                      ) : <span className="muted">分析未完成，请稍后自动刷新。</span>}
                    </div>
                    <button
                      type="button"
                      className="danger-ghost"
                      onClick={() => onDeleteRecording(item.asset_id)}
                      disabled={deletingRecordingId === item.asset_id}
                    >
                      {deletingRecordingId === item.asset_id ? '删除中...' : '删除录屏'}
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </article>
    </section>
  )
}
