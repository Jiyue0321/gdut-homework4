// 后端配置访问口令后会要求所有 /api/* 携带凭证。
// 前端在构建时通过 VITE_SITE_GATE 注入同一个值（见 vite.config.js）；未配置时保持原样。
function readGate() {
  return __BUILD_GATE__ || ''
}
const gate = readGate().trim()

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
    const fallback = response.status === 401
      ? '访问口令无效或未配置：请让前端的 VITE_SITE_GATE 与后端的口令保持一致。'
      : '请求失败，请检查 Python 服务后重试。'
    throw new ApiError(data?.detail || fallback, response.status)
  }
  if (response.status === 204) return
  if (responseType === 'blob') return response.blob()
  if (!response.headers.get('content-type')?.includes('application/json')) {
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
  history: (limit = 20) => request(`/history?limit=${limit}`),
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
