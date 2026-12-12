import test from 'node:test'
import assert from 'node:assert/strict'
import { summarizeRecording, trainingPlan } from '../src/pages/reportTrend.mjs'

function session(id, title, excerpt) {
  const item = { title, category: 'improvement', question_index: 1, time_range: '00:03', start_sec: 3 }
  return summarizeRecording({ asset_id: id }, {
    recording_id: id, review: { mode: 'review', items: [item] },
    qa_pairs: [{question_index: 1, evidence: [{...item, speaker: 'candidate', excerpt}]}],
  })
}

test('the current quote leads practice, with unique earlier sessions as context', () => {
  const a = session('a', '协作和指标', '第一次')
  const b = session('b', '表达和ｍｅｔｒｉｃｓ', '第二次')
  const cards = trainingPlan([a, a, b])
  assert.deepEqual(cards.map(c => c.count), [2, 1])
  assert.equal(cards[0].excerpt, '第二次')
  assert.equal(cards[0].previous[0].item.excerpt, '第一次')
  assert.equal(cards[1].theme, '表达与结构')
  assert.ok(cards.every(c => c.followUp && c.criterion))
})

test('unusable quotes and embedded Latin words do not start a drill', () => {
  assert.equal(session('a', '协作', '\u200b'), null)
  assert.deepEqual(trainingPlan([session('a', 'émetrics', '说明')]), [])
})
