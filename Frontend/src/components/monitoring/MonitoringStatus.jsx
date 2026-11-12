import { Activity, Gauge, Radio } from 'lucide-react'

function MonitoringStatus({ cameraIndex, cameraRequested }) {
  const statusText = cameraRequested ? 'Backend pending' : 'Not connected'

  return (
    <section className="monitoring-panel monitoring-status-panel">
      <div className="monitoring-panel-heading">
        <div>
          <p className="eyebrow">Connection overview</p>
          <h2>Monitoring status</h2>
        </div>
        <span className="pending-badge"><i />{statusText}</span>
      </div>
      <div className="monitoring-status-grid">
        <div className="monitoring-status-item">
          <Radio size={16} />
          <span>Camera {cameraIndex}</span>
          <strong>{statusText}</strong>
        </div>
        <div className="monitoring-status-item">
          <Gauge size={16} />
          <span>Processing FPS</span>
          <strong>—</strong>
        </div>
        <div className="monitoring-status-item">
          <Activity size={16} />
          <span>Detected classes</span>
          <strong>None yet</strong>
        </div>
      </div>
      <p className="monitoring-disclaimer">
        Camera controls are ready for Flask and OpenCV integration. No live feed or
        connection is being claimed in this frontend.
      </p>
    </section>
  )
}

export default MonitoringStatus
