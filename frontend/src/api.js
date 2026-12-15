// 后端配置访问口令后会要求所有 /api/* 携带凭证。
// 前端在构建时通过 VITE_SITE_GATE 注入同一个值（见 vite.config.js）；未配置时保持原样。
let gate = (__BUILD_GATE__ || '').trim()

// 手动输入的口令仅在本次页面内存中使用。
export function setGate(value) {
  gate = value.trim()
}

// 构建期或手动设置过口令后，后端已视为授权，可查看全部历史详情。
export function hasGate() {
  return gate !== ''
}

class ApiError extends Error {
  constructor(message, status = 0) {
    super(message)
    this.status = status
  }
}

function withGate(options) {
  if (!gate) return options
  return {
    ...options,
    headers: { ...(options.headers ?? {}), 'X-API-Token': gate },
  }
}

async function request(path, options = {}, responseType = 'json') {
  let response
  try {
    response = await fetch(`/api${path}`, withGate(options))
  } catch {
    throw new ApiError('无法连接 Python 服务，请检查服务是否已启动。')
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    if (response.status === 401) throw new ApiError('请输入有效的服务访问口令。', 401)
    const wait = Number(response.headers.get('Retry-After'))
    if (response.status === 429 && wait > 0) {
      throw new ApiError(`请求过于频繁，请在 ${wait} 秒后重试。`, 429)
    }
    throw new ApiError(data?.detail || '请求失败，请检查 Python 服务后重试。', response.status)
  }
  if (response.status === 204) return
  const type = response.headers.get('content-type') || ''
  if (responseType === 'blob' && !type.includes('text/html')) return response.blob()
  if (!type.includes('application/json')) {
    throw new ApiError('未收到 Python API 响应，请检查前端代理配置。')
  }
  return response.json()
}

function json(method, data) {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
}

export const api = {
  config: () => request('/config'),
  adminConfig: () => request('/admin/config'),
  bank: () => request('/questions'),
  history: ({ limit = 20, offset = 0, industry, phase } = {}) => {
    const query = new URLSearchParams({ limit, offset })
    if (industry) query.set('industry', industry)
    if (phase) query.set('phase', phase)
    return request(`/history?${query}`)
  },
  stats: () => request('/stats?days=7'),
  historyDetail: id => request(`/history/${encodeURIComponent(id)}`),
  historyReport: (id, format) => request(`/history/${encodeURIComponent(id)}/report/${format}`, {}, 'blob'),
  deleteHistory: id => request(`/history/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  asr: audio => request('/asr', {
    method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: audio,
  }),
  extract: file => request(`/documents/extract?filename=${encodeURIComponent(file.name)}`, {
    method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file,
  }),
  start: (id, input) => request(`/interviews/${id}`, json('PUT', input)),
  session: id => request(`/interviews/${id}`),
  answer: (id, answer, revision) => request(`/interviews/${id}/answers`, json('POST', { answer, revision })),
  retry: (id, revision) => request(`/interviews/${id}/retry`, json('POST', { revision })),
  end: id => request(`/interviews/${id}`, { method: 'DELETE' }),
  report: (id, format) => request(`/interviews/${id}/report/${format}`, {}, 'blob'),
}
