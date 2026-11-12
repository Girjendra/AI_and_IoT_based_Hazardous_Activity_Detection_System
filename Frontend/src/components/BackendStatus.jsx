import { useEffect, useState } from 'react'
import { fetchBackendHealth } from '../api/backendHealth'

const REQUEST_TIMEOUT_MS = 5000

function BackendStatus() {
  const [status, setStatus] = useState('loading')
  const [errorMessage, setErrorMessage] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)

    fetchBackendHealth({ signal: controller.signal })
      .then(() => {
        setStatus('connected')
        setErrorMessage('')
      })
      .catch((error) => {
        setStatus('disconnected')
        setErrorMessage(error.message)
      })
      .finally(() => clearTimeout(timeoutId))

    return () => {
      clearTimeout(timeoutId)
      controller.abort()
    }
  }, [])

  const statusLabel = {
    loading: 'Checking',
    connected: 'Connected',
    disconnected: 'Disconnected',
  }[status]

  return (
    <div
      className={`backend-status ${status}`}
      role="status"
      aria-live="polite"
      title={errorMessage || 'Flask backend health status'}
    >
      <i />
      <span>Backend: {statusLabel}</span>
    </div>
  )
}

export default BackendStatus
