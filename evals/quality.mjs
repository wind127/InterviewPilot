// Offline synthetic decisions. A thrown exception never counts as a correct rejection.
import { repeatedFocus, summarizeRecording } from '../apps/web/src/pages/reportTrend.mjs'

const fixtures = [
  ['numbers', true, '补充量化指标', '解释产出', '成果与量化'],
  ['star-method', true, '按 STAR 复述', '回答要有条理', '表达与结构'],
  ['design', true, '补充 trade-offs 和取舍', '解释架构', '技术与取舍'],
  ['owner', true, '说明 ownership', '界定职责', '协作与职责'],
  ['lowercase', true, 'show metrics', '业务价值', '成果与量化'],
  ['not-star', false, 'northstar', '说得简洁', '表达与结构'],
  ['not-metrics', false, 'discuss econometrics', '补充指标', '成果与量化'],
  ['different-themes', false, '补充技术细节', '回答更简洁', '技术与取舍'],
  ['same-session', false, '补充量化', '解释指标', '成果与量化', 'a'],
  ['wrong-speaker', false, '沟通', '协调团队', '协作与职责', 'b', 'interviewer'],
]

function recording(id, title, speaker) {
  const item = { category: 'improvement', question_index: 1, start_sec: 8, time_range: '00:08-00:12', title }
  const evidence = [{ speaker, start_sec: 8, time_range: item.time_range, excerpt: '我负责前端。' }]
  return summarizeRecording({ asset_id: id }, {
    recording_id: id, review: { mode: 'review', items: [item] },
    qa_pairs: [{ question_index: 1, evidence }],
  })
}

function probe(left, right, theme, id = 'b', speaker = 'candidate') {
  const rows = [recording('a', left, 'candidate'), recording(id, right, speaker)].filter(Boolean)
  return repeatedFocus(rows).some(row => row.theme === theme && row.examples.length === 2)
}

const cases = fixtures.map(([id, expected, ...args]) => {
  try {
    const actual = probe(...args)
    if (typeof actual !== 'boolean') throw new TypeError('Expected a binary decision')
    return { id, expected, actual }
  } catch (error) {
    return { id, expected, actual: null, error: error.name }
  }
})
const failures = cases.filter(row => row.expected !== row.actual).map(row => row.id)
console.log(JSON.stringify({ suite: 'InterviewPilot', version: 1, cases, failures }, null, 2))
if (failures.length) process.exitCode = 1
