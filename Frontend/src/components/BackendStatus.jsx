import { useBackendHealth } from '../api/BackendHealthContext'

function BackendStatus() {
  const health = useBackendHealth()
  const status = health.status
  const errorMessage = health.error

  const statusLabel = {
    loading: 'Checking',
    connected: 'Connected',
    disconnected: 'Disconnected',
  }[status]
  const lastSuccessLabel = health.lastSuccessfulAt
    ? new Date(health.lastSuccessfulAt).toLocaleTimeString()
    : ''

  return (
    <div
      className={`backend-status ${status}`}
      role="status"
      aria-live="polite"
      title={errorMessage || 'Flask backend health status'}
    >
      <i />
      <span>Backend: {statusLabel}{status === 'disconnected' && lastSuccessLabel ? ' · last success ' + lastSuccessLabel : ''}</span>
    </div>
  )
}

export default BackendStatus
