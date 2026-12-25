import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'

function toErrorMessage(error) { return error?.message || String(error) }
function formatTime(value) { if (!value) return '-'; return new Date(value).toLocaleString('zh-CN') }

const DEFAULT_OPTIONS = {
  question_focus: ['basic_knowledge', 'project_experience'],
  question_count: 10,
  difficulty: 'medium',
  convergence: 'convergent',
  interview_type: 'technical',
}

const FOCUS_OPTIONS = [
  { value: 'basic_knowledge', label: '基础知识' },
  { value: 'project_experience', label: '项目经历' },
  { value: 'internship_experience', label: '实习经历' },
]

export default function MockInterviewPage() {
  const [search] = useSearchParams()
  const defaultRecordingId = useMemo(() => search.get('recordingId') || '', [search])

  const [profile, setProfile] = useState(null)
  const [recordings, setRecordings] = useState([])
  const [questionAssets, setQuestionAssets] = useState([])
  const [selectedRecordingIds, setSelectedRecordingIds] = useState(defaultRecordingId ? [defaultRecordingId] : [])
  const [selectedQuestionAssetIds, setSelectedQuestionAssetIds] = useState([])
  const [questionAssetMode, setQuestionAssetMode] = useState('all')
  const [generationOptions, setGenerationOptions] = useState(DEFAULT_OPTIONS)
  const [session, setSession] = useState(null)
  const [questionId, setQuestionId] = useState('')
  const [answer, setAnswer] = useState('')
  const [followups, setFollowups] = useState([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [generating, setGenerating] = useState(false)

  const loadBase = async () => {
    try {
      const [profileRes, assetsRes] = await Promise.all([api.getCurrentProfile(), api.getCurrentAssets()])
      setProfile(profileRes)
      const ready = (assetsRes.recordings || []).filter((item) => item.has_report || item.latest_job?.status === 'completed')
      const questionRefs = assetsRes.question_assets || []
      setRecordings(ready)
      setQuestionAssets(questionRefs)
      if (!selectedRecordingIds.length && ready.length > 0) setSelectedRecordingIds([ready[0].asset_id])
      if (questionRefs.length > 0) {
        if (!selectedQuestionAssetIds.length) setSelectedQuestionAssetIds(questionRefs.map((item) => item.asset_id))
        setQuestionAssetMode((prev) => (prev === 'none' ? 'none' : 'all'))
      } else {
        setQuestionAssetMode('none')
        setSelectedQuestionAssetIds([])
      }
    } catch (e) {
      setError(`加载失败：${toErrorMessage(e)}`)
    }
  }

  useEffect(() => { loadBase() }, [])
  useEffect(() => { if (defaultRecordingId) setSelectedRecordingIds([defaultRecordingId]) }, [defaultRecordingId])

  const toggleRecording = (assetId) => {
    setSelectedRecordingIds((prev) => prev.includes(assetId) ? prev.filter((id) => id !== assetId) : [...prev, assetId])
  }

  const toggleQuestionAsset = (assetId) => {
    setSelectedQuestionAssetIds((prev) => prev.includes(assetId) ? prev.filter((id) => id !== assetId) : [...prev, assetId])
  }

  const updateQuestionAssetMode = (mode) => {
    setQuestionAssetMode(mode)
    if (mode === 'all') {
      setSelectedQuestionAssetIds(questionAssets.map((item) => item.asset_id))
      return
    }
    if (mode === 'none') {
      setSelectedQuestionAssetIds([])
      return
    }
    if (mode === 'manual' && !selectedQuestionAssetIds.length && questionAssets.length > 0) {
      setSelectedQuestionAssetIds([questionAssets[0].asset_id])
    }
  }

  const toggleFocus = (focusValue) => {
    setGenerationOptions((prev) => {
      const exists = prev.question_focus.includes(focusValue)
      const nextFocus = exists
        ? prev.question_focus.filter((item) => item !== focusValue)
        : [...prev.question_focus, focusValue]
      return {
        ...prev,
        question_focus: nextFocus.length ? nextFocus : ['basic_knowledge'],
      }
    })
  }

  const updateOption = (field, value) => {
    setGenerationOptions((prev) => ({ ...prev, [field]: value }))
  }

  const generateQuestions = async () => {
    if (!profile) return
    setGenerating(true)
    try {
      const generated = await api.generateMock(profile.profile_id, selectedRecordingIds, generationOptions, selectedQuestionAssetIds)
      setSession(generated)
      setQuestionId(generated.questions?.[0]?.question_id || '')
      setAnswer('')
      setFollowups([])
      setNotice(`已生成 ${generated.questions.length} 道模拟题。`)
      setError('')
    } catch (e) {
      setError(`生成失败：${toErrorMessage(e)}`)
    } finally {
      setGenerating(false)
    }
  }

  const generateFollowups = async () => {
    if (!session || !questionId) return setError('请先选择题目。')
    try {
      const res = await api.generateFollowups(session.session_id, questionId, answer)
      setFollowups(res.followups || [])
      setNotice('追问生成完成。')
      setError('')
    } catch (e) {
      setError(`追问生成失败：${toErrorMessage(e)}`)
    }
  }

  const selectedQuestion = session?.questions?.find((q) => q.question_id === questionId) || null
  const targetReportRecordingId = selectedRecordingIds[0] || recordings[0]?.asset_id || ''

  return (
    <section className="stack">
      <div className="hero compact">
        <h2>模拟面试</h2>
        <p>可按参数配置生成题目，并融合录屏问答与知识库作为上下文参考。</p>
      </div>
      {error && <div className="card error">{error}</div>}
      {notice && <div className="card status">{notice}</div>}

      <article className="card">
        <h3>出题来源</h3>
        {!recordings.length ? <p className="muted">暂无可用录屏报告。</p> : (
          <div className="checkbox-grid">
            {recordings.map((item) => (
              <label key={item.asset_id} className="checkbox-item">
                <input type="checkbox" checked={selectedRecordingIds.includes(item.asset_id)} onChange={() => toggleRecording(item.asset_id)} />
                <span>{item.file_name}</span>
                <small>{formatTime(item.created_at)}</small>
              </label>
            ))}
          </div>
        )}

        <div className="mock-config-grid">
          <div className="mock-config-item">
            <label htmlFor="question-asset-mode">知识库范围</label>
            <select
              id="question-asset-mode"
              value={questionAssetMode}
              onChange={(e) => updateQuestionAssetMode(e.target.value)}
              disabled={!questionAssets.length}
            >
              <option value="all">使用全部知识库</option>
              <option value="none">不使用知识库</option>
              <option value="manual">手动选择知识库</option>
            </select>
          </div>
          <div className="mock-config-item">
            <label>题型范围</label>
            <div className="mock-config-focuses">
              {FOCUS_OPTIONS.map((item) => (
                <label key={item.value} className="tiny-check">
                  <input
                    type="checkbox"
                    checked={generationOptions.question_focus.includes(item.value)}
                    onChange={() => toggleFocus(item.value)}
                  />
                  <span>{item.label}</span>
                </label>
              ))}
            </div>
          </div>

          <div className="mock-config-item">
            <label htmlFor="question-count">题目数量</label>
            <select
              id="question-count"
              value={generationOptions.question_count}
              onChange={(e) => updateOption('question_count', Number(e.target.value))}
            >
              {[5, 10, 15, 20, 25, 30].map((count) => <option key={count} value={count}>{count} 题</option>)}
            </select>
          </div>

          <div className="mock-config-item">
            <label htmlFor="question-difficulty">难易程度</label>
            <select
              id="question-difficulty"
              value={generationOptions.difficulty}
              onChange={(e) => updateOption('difficulty', e.target.value)}
            >
              <option value="easy">简单</option>
              <option value="medium">中等</option>
              <option value="hard">困难</option>
            </select>
          </div>

          <div className="mock-config-item">
            <label htmlFor="question-convergence">题目收敛程度</label>
            <select
              id="question-convergence"
              value={generationOptions.convergence}
              onChange={(e) => updateOption('convergence', e.target.value)}
            >
              <option value="convergent">收敛（围绕核心项目深挖）</option>
              <option value="divergent">发散（覆盖更广主题）</option>
            </select>
          </div>

          <div className="mock-config-item">
            <label htmlFor="interview-type">面试类型</label>
            <select
              id="interview-type"
              value={generationOptions.interview_type}
              onChange={(e) => updateOption('interview_type', e.target.value)}
            >
              <option value="technical">技术面</option>
              <option value="hr">HR 面</option>
              <option value="mixed">综合面</option>
            </select>
          </div>
        </div>

        {questionAssetMode === 'manual' && questionAssets.length > 0 ? (
          <div className="checkbox-grid">
            {questionAssets.map((item) => (
              <label key={item.asset_id} className="checkbox-item">
                <input type="checkbox" checked={selectedQuestionAssetIds.includes(item.asset_id)} onChange={() => toggleQuestionAsset(item.asset_id)} />
                <span>{item.file_name}</span>
                <small>{item.question_count} 条内容 · {formatTime(item.created_at)}</small>
              </label>
            ))}
          </div>
        ) : null}

        <div className="mock-toolbar">
          <div className="mock-toolbar-utils">
            <button type="button" className="ghost" onClick={() => setSelectedRecordingIds(recordings.map((i) => i.asset_id))}>全选录屏</button>
            <button type="button" className="ghost" onClick={() => setSelectedRecordingIds([])}>清空录屏</button>
            <button type="button" className="ghost" onClick={() => setGenerationOptions(DEFAULT_OPTIONS)}>恢复默认配置</button>
          </div>
          <button type="button" onClick={generateQuestions} disabled={!profile || generating}>{generating ? '生成中...' : '开始生成模拟题'}</button>
        </div>
        <p className="subtitle action-hint">提示：参数仅影响本次生成结果，不会修改历史记录。</p>
      </article>

      {session && (
        <>
          <article className="card">
            <div className="section-card-head">
              <h3>题目列表</h3>
              <span className="count-pill">{session.questions.length} 题</span>
            </div>
            <div className="qa-list-stack">
              {session.questions.map((q, index) => {
                const isActive = questionId === q.question_id
                return (
                  <div className={`qa-block ${isActive ? 'active' : ''}`} key={q.question_id}>
                    <div className="qa-block-body">
                      <span className="qa-block-index">第 {index + 1} 题</span>
                      <p className="qa-block-prompt">{q.prompt}</p>
                    </div>
                    <button
                      type="button"
                      className={isActive ? 'secondary active' : 'secondary'}
                      onClick={() => setQuestionId(q.question_id)}
                    >
                      {isActive ? '当前题目' : '开始练这题'}
                    </button>
                  </div>
                )
              })}
            </div>
          </article>

          <article className="card">
            <h3>追问训练</h3>
            <div className="drill-prompt-box">
              <span className="drill-prompt-label">当前题目</span>
              <p>{selectedQuestion?.prompt || '未选择'}</p>
            </div>
            <textarea rows={5} value={answer} onChange={(e) => setAnswer(e.target.value)} placeholder="输入你的回答，系统会继续追问。" />
            <div className="inline-actions">
              <button type="button" onClick={generateFollowups}>生成追问</button>
              {targetReportRecordingId && <Link className="button-link secondary" to={`/reports?recordingId=${targetReportRecordingId}`}>查看对应分析报告</Link>}
            </div>
            {followups.length > 0 && (
              <div className="followup-section">
                <p className="followup-heading">深入追问建议（{followups.length} 条）</p>
                <ol className="followup-list">
                  {followups.map((item, idx) => (
                    <li key={idx} className="followup-item">
                      <span className="followup-num">{idx + 1}</span>
                      <span>{item}</span>
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </article>
        </>
      )}
    </section>
  )
}
