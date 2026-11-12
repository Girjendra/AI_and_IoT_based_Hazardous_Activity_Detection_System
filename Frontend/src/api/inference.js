const DEFAULT_BACKEND_URL = 'http://127.0.0.1:5000'
const backendUrl = (import.meta.env.VITE_BACKEND_URL || DEFAULT_BACKEND_URL).replace(/\/$/, '')

async function parseErrorResponse(response, fallbackMessage) {
  let payload
  try {
    payload = await response.json()
  } catch {
    throw new Error(`${fallbackMessage} (HTTP ${response.status})`)
  }

  if (payload?.message) {
    throw new Error(payload.message)
  }
  throw new Error(`${fallbackMessage} (HTTP ${response.status})`)
}

async function postInference(path, fieldName, file, confidence) {
  const formData = new FormData()
  formData.append(fieldName, file)
  formData.append('confidence', String(confidence))

  let response
  try {
    response = await fetch(`${backendUrl}${path}`, {
      method: 'POST',
      body: formData,
    })
  } catch {
    throw new Error('Backend is unavailable')
  }

  return response
}

export async function inferImage(file, confidence = 0.25) {
  const response = await postInference(
    '/api/inference/image',
    'image',
    file,
    confidence,
  )

  if (!response.ok) {
    await parseErrorResponse(response, 'Image inference failed')
  }

  let payload
  try {
    payload = await response.json()
  } catch {
    throw new Error('Image inference returned invalid JSON')
  }

  if (payload?.status !== 'success' || !payload.data) {
    throw new Error(payload?.message || 'Image inference returned an unexpected response')
  }

  return payload.data
}

function getResponseFilename(response) {
  const disposition = response.headers.get('Content-Disposition') || ''
  const match = disposition.match(/filename="([^"]+)"/i)
  return match?.[1] || 'annotated-video.mp4'
}

export async function inferVideo(file, confidence = 0.25) {
  const response = await postInference(
    '/api/inference/video',
    'video',
    file,
    confidence,
  )

  if (!response.ok) {
    await parseErrorResponse(response, 'Video inference failed')
  }

  const contentType = response.headers.get('Content-Type') || ''
  if (!contentType.toLowerCase().startsWith('video/mp4')) {
    throw new Error('Video inference returned an unexpected content type')
  }

  return {
    blob: await response.blob(),
    filename: getResponseFilename(response),
  }
}
