const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000/api/v1'

// 兼容后端/历史数据中遗留的 "\uXXXX" 字符串，避免页面显示转义文本。
function decodeEscapedUnicode(text) {
  if (typeof text !== 'string') return text
  return text.replace(/\\u([0-9a-fA-F]{4})/g, (_, code) => String.fromCharCode(parseInt(code, 16)))
}

function normalizeResponse(value) {
  if (typeof value === 'string') return decodeEscapedUnicode(value)
  if (Array.isArray(value)) return value.map((item) => normalizeResponse(item))
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [key, normalizeResponse(item)]),
    )
  }
  return value
}

function normalizeDetail(detail) {
  if (!detail) return ''
  if (typeof detail === 'string') return decodeEscapedUnicode(detail)
  if (Array.isArray(detail)) {
    return detail
      .map((item) => (typeof item === 'string' ? decodeEscapedUnicode(item) : JSON.stringify(item)))
      .join(' / ')
  }
  return JSON.stringify(detail)
}

async function readErrorMessage(res) {
  const contentType = res.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    try {
      const payload = normalizeResponse(await res.json())
      const detail = normalizeDetail(payload?.detail)
      return detail || normalizeDetail(payload) || `请求失败（${res.status}）`
    } catch {
      return `请求失败（${res.status}）`
    }
  }

  const text = decodeEscapedUnicode(await res.text())
  return text || `请求失败（${res.status}）`
}

async function apiFetch(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options)
  if (!res.ok) {
    const message = await readErrorMessage(res)
    throw new Error(message)
  }
  if (res.status === 204) return null
  return normalizeResponse(await res.json())
}

async function apiFetchText(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options)
  if (!res.ok) {
    const message = await readErrorMessage(res)
    throw new Error(message)
  }
  return decodeEscapedUnicode(await res.text())
}

export const api = {
  getCurrentProfile: () => apiFetch('/profiles/current'),
  getProfileContext: () => apiFetch('/profiles/current/context'),
  getCurrentAssets: () => apiFetch('/assets/current'),

  createProfile: (displayName) =>
    apiFetch('/profiles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ display_name: displayName }),
    }),

  uploadResume: (file) => {
    const form = new FormData()
    form.append('file', file)
    return apiFetch('/assets/resume', { method: 'POST', body: form })
  },

  uploadRecording: (file) => {
    const form = new FormData()
    form.append('file', file)
    return apiFetch('/assets/recordings', { method: 'POST', body: form })
  },

  uploadQuestionAsset: (file) => {
    const form = new FormData()
    form.append('file', file)
    return apiFetch('/assets/questions', { method: 'POST', body: form })
  },

  deleteResume: (assetId) => apiFetch(`/assets/resume/${assetId}`, { method: 'DELETE' }),
  deleteRecording: (assetId) => apiFetch(`/assets/recordings/${assetId}`, { method: 'DELETE' }),
  deleteQuestionAsset: (assetId) => apiFetch(`/assets/questions/${assetId}`, { method: 'DELETE' }),

  getJob: (jobId) => apiFetch(`/jobs/${jobId}`),
  getReport: (recordingId) => apiFetch(`/reports/${recordingId}`),
  getReportNotes: (recordingId) => apiFetchText(`/reports/${recordingId}/notes`),

  generateMock: (profileId, recordingIds = [], options = {}, questionAssetIds = []) =>
    apiFetch('/mock-sessions/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        profile_id: profileId,
        recording_ids: recordingIds,
        options,
        question_asset_ids: questionAssetIds,
      }),
    }),

  generateFollowups: (sessionId, questionId, candidateAnswer) =>
    apiFetch(`/mock-sessions/${sessionId}/followups`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question_id: questionId, candidate_answer: candidateAnswer }),
    }),
}
