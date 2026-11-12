const DEFAULT_BACKEND_URL = 'http://127.0.0.1:5000'
const backendUrl = (import.meta.env.VITE_BACKEND_URL || DEFAULT_BACKEND_URL).replace(/\/$/, '')

export async function fetchBackendHealth({ signal } = {}) {
  let response

  try {
    response = await fetch(`${backendUrl}/api/health`, { signal })
  } catch (error) {
    throw new Error(error.name === 'AbortError' ? 'Health request timed out' : 'Backend is unavailable')
  }

  if (!response.ok) {
    throw new Error(`Health request failed with HTTP ${response.status}`)
  }

  let payload
  try {
    payload = await response.json()
  } catch {
    throw new Error('Health endpoint returned invalid JSON')
  }

  if (payload?.status !== 'success' || payload?.backend !== 'running') {
    throw new Error('Health endpoint returned an unexpected response')
  }

  return payload
}
