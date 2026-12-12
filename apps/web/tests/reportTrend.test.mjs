import test from 'node:test'
import assert from 'node:assert/strict'
import { earlierRecordings, repeatedFocus, summarizeRecording } from '../src/pages/reportTrend.mjs'

function asset(id, date) {
  return { asset_id: id, has_report: true, created_at: date }
}
const first = asset('first', '2026-02-01T01:00:00+08:00')
const second = asset('second', '2026-02-01T00:00:00Z')
const current = asset('current', '2026-02-03T00:00:00Z')
const opinion = { category: 'improvement', title: '缺少量化指标', question_index: 1, start_sec: 12, time_range: '00:12-00:21' }
function fixture(recording) {
  return {
    recording_id: recording.asset_id,
    qa_pairs: [
      { question_index: 1, evidence: [{ ...opinion, speaker: 'candidate', excerpt: '首月增长' }] },
      { question_index: 2, evidence: [] },
    ],
    review: { mode: 'review', items: [opinion, { ...opinion, detail: '数字' },
      { ...opinion, category: 'strength' }, { ...opinion, question_index: 2 }, { ...opinion, category: 'pending' }] },
  }
}

test('older reports are ordered by actual upload time', () => {
  assert.deepEqual(earlierRecordings([current, first, second, asset('invalid', ''), { ...first, has_report: false }],current), [second,first])
})
test('one citation per question and category, across separate sessions', () => {
  const row = summarizeRecording(first, fixture(first))
  assert.equal(row.covered, 1)
  assert.equal(row.total, 2)
  assert.equal(row.byCategory.improvement.size, 1)
  assert.equal(row.byCategory.strength.size, 1)
  assert.equal(repeatedFocus([row]).length, 0)
  const [theme] = repeatedFocus([row, summarizeRecording(second, fixture(second))])
  assert.equal(theme.theme, '成果与量化')
  assert.deepEqual(theme.examples.map(entry => entry.asset.asset_id), ['first', 'second'])
})
test('no fabricated zeros from legacy, mismatched, practice or unverified sources', () => {
  assert.equal(summarizeRecording(second, fixture(first)), null)
  for (const mode of ['legacy', 'practice']) {
    const report = fixture(first)
    report.review.mode = mode
    assert.equal(summarizeRecording(first, report), null)
  }
  const report = fixture(first)
  report.qa_pairs[0].evidence[0].speaker = 'interviewer'
  assert.equal(summarizeRecording(first, report), null)
})

test('blank quotes, duplicate anchors and ambiguous question numbers cannot be opened reliably', () => {
  for (const breakLink of [
    pair => { pair.evidence[0].excerpt = '  ' },
    pair => pair.evidence.push({ ...pair.evidence[0], speaker: 'interviewer' }),
    (pair, report) => report.qa_pairs.push(pair),
    (pair, report) => { pair.evidence[0].start_sec = -1; report.review.items = [{ ...opinion, start_sec: -1 }] },
  ]) {
    const report = fixture(first)
    breakLink(report.qa_pairs[0], report)
    assert.equal(summarizeRecording(first, report), null)
  }
})

test('English theme keywords work next to Chinese but not inside unrelated words', () => {
  function focus(title) {
    const report = fixture(first)
    report.review.items = [{ ...opinion, title }]
    return [...summarizeRecording(first, report).focus.keys()]
  }
  assert.deepEqual(focus('northstar econometrics homeownership tradeXoff'), [])
  assert.deepEqual(focus('使用STAR，给出metrics并解释trade-offs与ownership'), [
    '成果与量化', '表达与结构', '技术与取舍', '协作与职责',
  ])
})

test('duplicated recordings cannot create a recurring theme', () => {
  assert.deepEqual(earlierRecordings([first, { ...first }, second], current), [second, first])
  const row = summarizeRecording(first, fixture(first))
  assert.deepEqual(repeatedFocus([row, row]), [])
})
