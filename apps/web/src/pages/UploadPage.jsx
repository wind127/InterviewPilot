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
            <div><p className="context-title">专业背景</p><p>{context.professional_background || '-'}</p></div>
            <div><p className="context-title">项目背景</p><p>{context.project_background || '-'}</p></div>
            <div><p className="context-title">核心能力</p><p>{(context.topic_tags || []).join('、') || '-'}</p></div>
          </div>
        )}
      </article>

      <div className="grid two">
        <article className="card">
          <h3>上传简历（PDF）</h3>
          <input type="file" accept=".pdf" onChange={(e) => setResumeFile(e.target.files?.[0] || null)} />
          <p className="subtitle">当前文件：{resumeFile?.name || '未选择'}</p>
          <button onClick={onUploadResume} disabled={!resumeFile || uploadingResume}>{uploadingResume ? '上传中...' : '上传简历'}</button>
        </article>

        <article className="card">
          <h3>上传录屏（MP4）</h3>
          <input type="file" accept=".mp4" onChange={(e) => setRecordingFile(e.target.files?.[0] || null)} />
          <p className="subtitle">当前文件：{recordingFile?.name || '未选择'}</p>
          <button onClick={onUploadRecording} disabled={!recordingFile || uploadingRecording}>{uploadingRecording ? '上传中...' : '上传录屏'}</button>
        </article>

        <article className="card">
          <h3>上传知识库（TXT/MD）</h3>
          <input type="file" accept=".txt,.md,text/plain,text/markdown" onChange={(e) => setQuestionFile(e.target.files?.[0] || null)} />
          <p className="subtitle">当前文件：{questionFile?.name || '未选择'}</p>
          <button onClick={onUploadQuestionAsset} disabled={!questionFile || uploadingQuestionFile}>{uploadingQuestionFile ? '上传中...' : '上传知识库'}</button>
        </article>
      </div>

      <article className="card">
        <h3>简历</h3>
        {resumes.length === 0 ? <p className="muted">暂无简历。</p> : (
          <table className="table"><thead><tr><th>文件名</th><th>状态</th><th>时间</th><th>操作</th></tr></thead><tbody>
            {resumes.map((item) => <tr key={item.asset_id}><td>{item.file_name}</td><td>{resumeStatusLabel(item.parse_status)}</td><td>{formatTime(item.created_at)}</td><td><button className="secondary" onClick={() => onDeleteResume(item.asset_id)} disabled={deletingResumeId===item.asset_id}>{deletingResumeId===item.asset_id ? '删除中...' : '删除'}</button></td></tr>)}
          </tbody></table>
        )}
      </article>

      <article className="card">
        <h3>知识库</h3>
        {questionAssets.length === 0 ? <p className="muted">暂无知识库。</p> : (
          <table className="table"><thead><tr><th>文件名</th><th>状态</th><th>条目数</th><th>时间</th><th>操作</th></tr></thead><tbody>
            {questionAssets.map((item) => <tr key={item.asset_id}><td>{item.file_name}</td><td>{item.parse_status}</td><td>{item.question_count}</td><td>{formatTime(item.created_at)}</td><td><button className="secondary" onClick={() => onDeleteQuestionAsset(item.asset_id)} disabled={deletingQuestionAssetId===item.asset_id}>{deletingQuestionAssetId===item.asset_id ? '删除中...' : '删除'}</button></td></tr>)}
          </tbody></table>
        )}
      </article>

      <article className="card">
        <h3>录屏</h3>
        {recordings.length === 0 ? <p className="muted">暂无录屏。</p> : (
          <div className="recording-list">
            {recordings.map((item) => {
              const latestJob = item.latest_job
              const progress = latestJob?.progress_percent || 0
              const ready = item.has_report || latestJob?.status === 'completed'
              return (
                <div key={item.asset_id} className="recording-item">
                  <div className="recording-head">
                    <p className="recording-name"><strong>{item.file_name}</strong></p>
                    <p className="subtitle">{formatBytes(item.size_bytes)} · {formatTime(item.created_at)}</p>
                  </div>
                  {latestJob ? (
                    <>
                      <div className="recording-stats">
                        <span>状态：{labelOf(latestJob.status, STATUS_LABEL)}</span>
                        <span>阶段：{labelOf(latestJob.current_stage, STAGE_LABEL)}</span>
                        <span>进度：{progress}%</span>
                        <span>预计剩余：{formatEta(latestJob.eta_seconds)}</span>
                      </div>
                      <div className="progress-track"><div className="progress-fill" style={{ width: `${progress}%` }} /></div>
                    </>
                  ) : <p className="subtitle">尚未启动分析任务</p>}
                  <div className="inline-actions recording-actions">
                    {ready ? <><Link className="button-link" to={`/reports?recordingId=${item.asset_id}`}>查看分析报告</Link><Link className="button-link secondary" to={`/mock?recordingId=${item.asset_id}`}>基于该录屏开始模拟面试</Link></> : <span className="muted">分析未完成，请稍后自动刷新。</span>}
                    <button className="secondary" onClick={() => onDeleteRecording(item.asset_id)} disabled={deletingRecordingId===item.asset_id}>{deletingRecordingId===item.asset_id ? '删除中...' : '删除录屏'}</button>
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
