class ApiError extends Error {
  constructor(message, status = 0) {
    super(message)
    this.status = status
  }
}

async function request(path, options = {}, responseType = 'json') {
  let response
  try {
    response = await fetch(`/api${path}`, options)
  } catch {
    throw new ApiError('无法连接 Python 服务，请检查服务是否已启动。')
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new ApiError(data?.detail || '请求失败，请检查 Python 服务后重试。', response.status)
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
