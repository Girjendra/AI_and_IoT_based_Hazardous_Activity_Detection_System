const DEFAULT_BACKEND_URL = 'http://127.0.0.1:5000'
const backendUrl = (import.meta.env.VITE_BACKEND_URL || DEFAULT_BACKEND_URL).replace(/\/$/, '')

async function iotRequest(path, { signal, method = 'GET' } = {}) {
  let response

  try {
    response = await fetch(`${backendUrl}${path}`, {
      signal,
      method,
      headers: { Accept: 'application/json' },
    })
  } catch (error) {
    if (error.name === 'AbortError') {
      throw error
    }
    throw new Error('IoT backend is unavailable')
  }

  let payload
  try {
    payload = await response.json()
  } catch {
    throw new Error('IoT endpoint returned invalid JSON')
  }

  if (!response.ok || payload?.status !== 'success') {
    throw new Error(payload?.message || `IoT request failed with HTTP ${response.status}`)
  }

  return payload
}

export function fetchLatestSensorReadings({ signal } = {}) {
  return iotRequest('/api/iot/readings/latest', { signal })
}

export function fetchSensorStatus({ signal } = {}) {
  return iotRequest('/api/iot/status', { signal })
}

export function fetchIoTSourceStatus({ signal } = {}) {
  return iotRequest('/api/iot/source/status', { signal })
}

export function startIoTSimulator() {
  return iotRequest('/api/iot/source/simulator/start', { method: 'POST' })
}

export function stopIoTSimulator() {
  return iotRequest('/api/iot/source/simulator/stop', { method: 'POST' })
}

export function connectIoTESP32() {
  return iotRequest('/api/iot/source/esp32/connect', { method: 'POST' })
}
