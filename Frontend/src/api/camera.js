const DEFAULT_BACKEND_URL = 'http://127.0.0.1:5000'
const backendUrl = (import.meta.env.VITE_BACKEND_URL || DEFAULT_BACKEND_URL).replace(/\/$/, '')

export const cameraStreamUrl = `${backendUrl}/api/camera/stream`

async function cameraRequest(path, options = {}) {
  const controller = new AbortController()
  let timedOut = false
  const timeout = window.setTimeout(() => {
    timedOut = true
    controller.abort()
  }, options.timeout ?? 8000)
  const { timeout: _timeout, signal: externalSignal, ...fetchOptions } = options
  const abortFromCaller = () => controller.abort()
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort()
    } else {
      externalSignal.addEventListener('abort', abortFromCaller, { once: true })
    }
  }
  let response

  try {
    response = await fetch(`${backendUrl}${path}`, {
      ...fetchOptions,
      signal: controller.signal,
      headers: {
        Accept: 'application/json',
        ...(fetchOptions.headers || {}),
      },
    })
  } catch (error) {
    if (error.name === 'AbortError') {
      if (timedOut) {
        throw new Error('Camera request timed out')
      }
      throw error
    }
    throw new Error('Camera backend is unavailable')
  } finally {
    window.clearTimeout(timeout)
    externalSignal?.removeEventListener('abort', abortFromCaller)
  }

  let payload
  try {
    payload = await response.json()
  } catch {
    throw new Error('Camera endpoint returned invalid JSON')
  }

  if (!response.ok || payload?.status !== 'success') {
    const error = new Error(payload?.message || `Camera request failed with HTTP ${response.status}`)
    error.status = response.status
    throw error
  }

  return payload
}

export function fetchCameraStatus({ signal } = {}) {
  return cameraRequest('/api/camera/status', { signal, timeout: 5000 })
}

export function fetchLatestCameraDetections({ signal } = {}) {
  return cameraRequest('/api/camera/detections/latest', { signal, timeout: 5000 })
}

function detectionEventQuery({ cameraIndex, limit, afterTimestamp, afterEventId } = {}) {
  const params = new URLSearchParams()
  if (cameraIndex !== undefined && cameraIndex !== null && cameraIndex !== 'all') {
    params.set('camera_index', cameraIndex)
  }
  if (limit !== undefined && limit !== null) {
    params.set('limit', limit)
  }
  if (afterTimestamp !== undefined && afterTimestamp !== null) {
    params.set('after_timestamp', afterTimestamp)
  }
  if (afterEventId !== undefined && afterEventId !== null) {
    params.set('after_event_id', afterEventId)
  }
  const query = params.toString()
  return query ? `?${query}` : ''
}

export function fetchDetectionEventHistory({
  cameraIndex,
  limit = 100,
  afterTimestamp,
  afterEventId,
  signal,
} = {}) {
  return cameraRequest(
    `/api/camera/detection-events/history${detectionEventQuery({ cameraIndex, limit, afterTimestamp, afterEventId })}`,
    { signal, timeout: 10000 },
  )
}

export async function fetchLatestPersistedDetectionEvent({ cameraIndex, signal } = {}) {
  try {
    return await cameraRequest(
      `/api/camera/detection-events/latest${detectionEventQuery({ cameraIndex })}`,
      { signal, timeout: 5000 },
    )
  } catch (error) {
    if (error.status === 404) {
      return { status: 'success', data: null }
    }
    throw error
  }
}

export function fetchPersistedDetectionSummary({ signal } = {}) {
  return cameraRequest('/api/camera/detection-events/summary', { signal, timeout: 10000 })
}

export function clearPersistedDetectionHistory() {
  return cameraRequest('/api/camera/detection-events/history', {
    method: 'DELETE',
    timeout: 10000,
  })
}

export function startCamera(cameraIndex) {
  return cameraRequest('/api/camera/start', {
    method: 'POST',
    timeout: 45000,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ camera_index: cameraIndex }),
  })
}

export function stopCamera() {
  return cameraRequest('/api/camera/stop', { method: 'POST' })
}
