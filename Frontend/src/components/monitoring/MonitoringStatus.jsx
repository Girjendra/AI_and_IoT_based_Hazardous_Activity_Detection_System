import { Activity, Gauge, Radio } from 'lucide-react'

function MonitoringStatus({ cameraIndex, cameraStatus, backendConnection, lastUpdatedAt }) {
  const backendUnavailable = backendConnection === 'disconnected'
  const statusText = backendUnavailable
    ? 'Backend unavailable'
    : backendConnection === 'loading'
      ? 'Checking backend'
      : cameraStatus.running
        ? 'Connected'
        : 'Stopped'
  const resolution = cameraStatus.resolution
    ? `${cameraStatus.resolution.width} × ${cameraStatus.resolution.height}`
    : '—'
  const updatedAtText = lastUpdatedAt
    ? new Date(lastUpdatedAt).toLocaleString()
    : 'No successful status update yet'

  return (
    <section className="monitoring-panel monitoring-status-panel">
      <div className="monitoring-panel-heading">
        <div>
          <p className="eyebrow">Connection overview</p>
          <h2>Monitoring status</h2>
        </div>
        <span className={`pending-badge ${cameraStatus.running && !backendUnavailable ? 'connected-badge' : ''}`}><i />{statusText}</span>
      </div>
      <div className="monitoring-status-grid">
        <div className="monitoring-status-item">
          <Radio size={16} />
          <span>Camera {cameraIndex}</span>
          <strong>{backendUnavailable ? 'Last known state' : `Camera ${cameraStatus.camera_index ?? cameraIndex}`}</strong>
        </div>
        <div className="monitoring-status-item">
          <Activity size={16} />
          <span>Resolution</span>
          <strong>{resolution}</strong>
        </div>
        <div className="monitoring-status-item">
          <Gauge size={16} />
          <span>Processing FPS</span>
          <strong>{cameraStatus.processing_fps ? cameraStatus.processing_fps.toFixed(2) : '0.00'}</strong>
        </div>
        <div className="monitoring-status-item">
          <Activity size={16} />
          <span>Detected classes</span>
          <strong>None yet</strong>
        </div>
      </div>
      <p className="monitoring-disclaimer">
        {backendUnavailable
          ? `Camera status is temporarily unavailable. Showing the last known camera values from ${updatedAtText}.`
          : `Status values are reported by Flask. Last successful update: ${updatedAtText}.`}
      </p>
    </section>
  )
}

export default MonitoringStatus
