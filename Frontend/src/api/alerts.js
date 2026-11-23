const DEFAULT_BACKEND_URL = 'http://127.0.0.1:5000'
const backendUrl = (import.meta.env.VITE_BACKEND_URL || DEFAULT_BACKEND_URL).replace(/\/$/, '')

async function alertsRequest(path, { signal, method = 'GET' } = {}) {
  const controller = new AbortController()
  let timedOut = false
  const timeoutId = window.setTimeout(() => {
    timedOut = true
    controller.abort()
  }, 6000)
  const abortFromCaller = () => controller.abort()
  if (signal) {
    if (signal.aborted) controller.abort()
    else signal.addEventListener('abort', abortFromCaller, { once: true })
  }
  let response

  try {
    response = await fetch(`${backendUrl}${path}`, {
      signal: controller.signal,
      method,
      headers: { Accept: 'application/json' },
    })
  } catch (error) {
    if (error.name === 'AbortError') {
      if (timedOut) throw new Error('Alert request timed out')
      throw error
    }
    throw new Error('Alert backend is unavailable')
  } finally {
    window.clearTimeout(timeoutId)
    signal?.removeEventListener('abort', abortFromCaller)
  }

  let payload
  try {
    payload = await response.json()
  } catch {
    throw new Error('Alert endpoint returned invalid JSON')
  }

  if (!response.ok || payload?.status !== 'success') {
    throw new Error(payload?.message || `Alert request failed with HTTP ${response.status}`)
  }

  return payload
}

export function fetchAlertSummary({ signal } = {}) {
  return alertsRequest('/api/alerts/summary', { signal })
}

export function fetchAlerts({ status, severity, signal } = {}) {
  const params = new URLSearchParams()
  if (status && status !== 'all') {
    params.set('status', status)
  }
  if (severity && severity !== 'all') {
    params.set('severity', severity)
  }
  const query = params.toString()
  return alertsRequest(`/api/alerts${query ? `?${query}` : ''}`, { signal })
}

export function fetchAlert(alertId, { signal } = {}) {
  return alertsRequest(`/api/alerts/${encodeURIComponent(alertId)}`, { signal })
}

export function deleteAlert(alertId) {
  return alertsRequest(`/api/alerts/${encodeURIComponent(alertId)}`, { method: 'DELETE' })
}

export function clearResolvedAlertHistory() {
  return alertsRequest('/api/alerts/history/resolved', { method: 'DELETE' })
}

export function clearAllAlertHistory() {
  return alertsRequest('/api/alerts/history?confirm=true', { method: 'DELETE' })
}
