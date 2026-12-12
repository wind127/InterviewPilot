const themes = [
  ['成果与量化', /量化|数据支撑|指标|百分比|业务结果|业务价值|产出|成效|\bmetrics?\b/i],
  ['表达与结构', /表达|结构化|条理|逻辑性|啰嗦|冗长|简洁|重点|\bSTAR\b/i],
  ['技术与取舍', /技术|原理|复杂度|性能|设计|架构|权衡|取舍|方案对比|\btrade[-\s]?offs?\b/i],
  ['协作与职责', /协作|协同|沟通|团队|冲突|职责|个人贡献|推动|\bownership\b/i],
]

export function earlierRecordings(recordings, selected) {
  const date = Date.parse(selected.created_at)
  const ordered = recordings.filter(row => row.has_report && row.asset_id && row.asset_id !== selected.asset_id &&
    Date.parse(row.created_at) < date).sort((left, right) => Date.parse(right.created_at) - Date.parse(left.created_at))
  const seen = new Set()
  return ordered.filter(row => {
    if (seen.has(row.asset_id)) return false
    seen.add(row.asset_id)
    return true
  })
}

export function summarizeRecording(asset, report) {
  if (report?.recording_id !== asset.asset_id || report.review?.mode !== 'review' ||
      !Array.isArray(report.qa_pairs) || !Array.isArray(report.review.items)) return null
  const questions = new Map()
  for (const pair of report.qa_pairs) {
    const index = pair?.question_index
    if (!Number.isInteger(index) || questions.has(index)) return null
    questions.set(index, pair)
  }
  const covered = new Set()
  const byCategory = { strength: new Map(), improvement: new Map(), observation: new Map() }
  const focus = new Map()
  for (const item of report.review.items) {
    const index = item?.question_index
    const pair = questions.get(index)
    if (!pair || !Object.hasOwn(byCategory, item.category) ||
        !Number.isFinite(item.start_sec) || item.start_sec < 0 ||
        typeof item.time_range !== 'string' || !item.time_range.trim() || !Array.isArray(pair.evidence)) continue
    // The report link targets a question and timestamp, so a second match is ambiguous.
    const anchors = pair.evidence.filter(source => source?.start_sec === item.start_sec && source.time_range)
    const source = anchors[0]
    if (anchors.length !== 1 || source.speaker !== 'candidate' || source.time_range !== item.time_range ||
        typeof source.excerpt !== 'string' || !source.excerpt.trim()) continue
    covered.add(index)
    const group = byCategory[item.category]
    if (!group.has(index)) group.set(index, item)
    if (item.category !== 'improvement') continue
    const description = [item.title, item.detail].filter(Boolean).join(' ')
    for (const [theme, pattern] of themes) {
      if (pattern.test(description) && !focus.has(theme)) focus.set(theme, item)
    }
  }
  if (!covered.size) return null
  return { asset, total: questions.size, covered: covered.size, byCategory, focus }
}

export function repeatedFocus(summaries) {
  const distinct = Array.from(new Map(summaries.map(row => [row.asset.asset_id, row])).values())
  return themes.map(([theme]) => ({
    theme,
    examples: distinct.filter(row => row.focus.has(theme)).map(row => ({
      asset: row.asset, item: row.focus.get(theme),
    })),
  })).filter(row => row.examples.length >= 2)
}
