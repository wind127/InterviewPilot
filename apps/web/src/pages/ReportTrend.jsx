import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { earlierRecordings, repeatedFocus, summarizeRecording, trainingPlan } from './reportTrend.mjs'

const categories = { strength: '亮点', improvement: '待改进', observation: '观察' }
const dateOf = asset => new Date(asset.created_at).toLocaleDateString('zh-CN')

function Source({ asset, item }) {
  return (
    <Link to={{ search: '?recordingId=' + encodeURIComponent(asset.asset_id),
      hash: '#qa-' + item.question_index + '-at-' + item.start_sec }}>
      {dateOf(asset)} · Q{item.question_index} · {item.time_range}　{item.title || item.detail}
    </Link>
  )
}

function Practice({ rows }) {
  const cards = trainingPlan(rows)
  const [selected, setSelected] = useState('')
  const [work, setWork] = useState({})
  const card = cards.find(entry => entry.theme === selected) ?? cards[0]
  if (!card) return null
  const state = work[card.theme] ?? {}
  const update = patch => setWork(prev => ({ ...prev, [card.theme]: { ...prev[card.theme], ...patch } }))
  const done = cards.filter(entry => work[entry.theme]?.rating === '已做到').length
  return <section className="practice" aria-label="循证练习">
    <header><h4>本场练习</h4><span className="practice-progress-badge" aria-live="polite">自评达标 {done} / {cards.length}</span></header>
    <div className="practice-choices">{cards.map(entry => <button key={entry.theme}
      aria-pressed={entry.theme === card.theme} onClick={() => setSelected(entry.theme)}>
      {entry.theme} · 见于 {entry.count} 场{work[entry.theme]?.rating && ' · ' + work[entry.theme].rating}
    </button>)}</div>
    <blockquote>{card.excerpt}</blockquote>
    <Source asset={card.asset} item={card.item} />
    {card.previous.length > 0 && <details><summary>对照此前的原话</summary>
      {card.previous.map(({ asset, item }) => <div key={asset.asset_id}>
        <p>{item.excerpt}</p><Source asset={asset} item={item} />
      </div>)}</details>}
    <p><strong>第一轮　</strong>{card.prompt}</p>
    <textarea aria-label="重答草稿" rows={3} maxLength={2400} placeholder="写下新的回答，也可以直接口述"
      value={state.draft ?? ''} onChange={event => update({ draft: event.target.value, rating: '' })} />
    {!state.reveal ? <button onClick={() => update({ reveal: true })}>进入追问</button> : <>
      <p><strong>追问　</strong>{card.followUp}</p>
      <p>对照自评　{card.criterion}</p>
      <div className="practice-choices">{['再练一次', '已做到'].map(rating =>
        <button key={rating} aria-pressed={state.rating === rating}
          onClick={() => update({ rating, reveal: rating !== '再练一次' })}>{rating}</button>)}</div>
    </>}
    <p className="report-hint">只列本场有原话的改进主题，按涉及场次排序。草稿与自评仅在本页保留，切换报告或刷新会清空。</p>
  </section>
}

function TrendRows({ rows }) {
  const repeated = repeatedFocus(rows)
  return <>
    <div className="trend-grid">
      {rows.map(({ asset, total, covered, byCategory }, index) => (
        <article key={asset.asset_id}>
          <strong>{index === rows.length - 1 ? '本场' : dateOf(asset)} · {asset.file_name}</strong>
          <div className="trend-meter" aria-hidden="true"><span style={{ width: (covered / total * 100) + '%' }} /></div>
          <span className="trend-coverage">{covered} / {total} 题有引用</span>
          <p>亮点 {byCategory.strength.size} 题 · 待改进 {byCategory.improvement.size} 题</p>
          <details>
            <summary>查看对应回答</summary>
            {Object.entries(byCategory).map(([category, items]) => Array.from(items.values(), item => (
              <div key={category + item.question_index}>
                {categories[category]} · <Source asset={asset} item={item} />
              </div>
            )))}
          </details>
        </article>
      ))}
    </div>
    <h4 className="trend-themes-title">多场提到的改进主题</h4>
    {repeated.length ? repeated.map(({ theme, examples }) => (
      <details key={theme}>
        <summary>{theme} · {examples.length} 场</summary>
        {examples.map(({asset, item}) => <div key={asset.asset_id}><Source asset={asset} item={item} /></div>)}
      </details>
    )) : <p className="report-hint">没有匹配到重复主题。未提及不代表问题已经解决。</p>}
    <p className="report-hint">按录屏上传时间排列。每题在同类中只计一次，可同时有亮点和改进意见。条形表示引用覆盖率，主题按意见关键词归类，均不能直接衡量能力变化。</p>
  </>
}

export default function ReportTrend({ recordings, selected, report }) {
  const previous = useMemo(() => earlierRecordings(recordings, selected), [recordings, selected])
  const current = useMemo(() => summarizeRecording(selected, report), [selected, report])
  const [choice, setChoice] = useState('')
  const [result, setResult] = useState(null)
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    if (!choice || !current) return
    let active = true
    const targets = choice === 'recent' ? previous.slice(0, 4).reverse() : previous.filter(asset => 'id:' + asset.asset_id === choice)
    Promise.allSettled(targets.map(async asset => summarizeRecording(asset, await api.getReport(asset.asset_id))))
      .then(results => {
        if (!active) return
        const rows = results.flatMap(entry => entry.status === 'fulfilled' && entry.value ? [entry.value] : [])
        setResult({ rows, skipped: results.filter(entry => entry.status === 'fulfilled' && !entry.value).length,
          failed: results.filter(entry => entry.status === 'rejected').length })
      })
    return () => { active = false }
  }, [choice, current, previous, retry])

  if (!current) return null
  if (!previous.length) return <Practice key={selected.asset_id} rows={[current]} />
  return (
    <section className="report-trend" aria-label="历史表现对比">
      <div className="review-head">
        <h3>历史表现对比</h3>
        <select aria-label="对比范围" value={choice} onChange={event => { setResult(null); setChoice(event.target.value) }}>
          <option value="">选择较早的报告</option>
          {previous.length > 1 && <option value="recent">最近 {Math.min(5, previous.length + 1)} 场（含本场）</option>}
          {previous.map(asset => <option key={asset.asset_id} value={'id:' + asset.asset_id}>
            {dateOf(asset)} · {asset.file_name}
          </option>)}
        </select>
      </div>
      {!choice && <p className="report-hint">选择后在本地比对有回答引用的意见，无需重新分析录屏。</p>}
      {choice && !result && <p role="status">正在读取所选报告…</p>}
      {result && <>
        {result.failed > 0 && <p role="alert">{result.failed} 场读取失败，未计入。
          <button onClick={() => { setResult(null); setRetry(value => value + 1) }}>重新读取</button></p>}
        {result.skipped > 0 && <p role="status">已排除 {result.skipped} 场自查、旧版或缺少有效引用的报告。</p>}
        {result.rows.length > 0 && <TrendRows rows={[...result.rows, current]} />}
      </>}
      <Practice key={selected.asset_id} rows={[...(result?.rows ?? []), current]} />
    </section>
  )
}
