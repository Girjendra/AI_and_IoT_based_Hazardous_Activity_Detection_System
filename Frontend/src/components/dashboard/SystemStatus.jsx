import { Camera, Cpu, Server } from 'lucide-react'

function SystemStatus({ cameraRunning, backendAvailable }) {
  const cameraValue = cameraRunning === null ? 'Unknown' : cameraRunning ? 'Running' : 'Stopped'
  const cameraTone = cameraRunning === true ? 'ready' : 'offline'
  const backendValue = backendAvailable === null ? 'Unknown' : backendAvailable ? 'Connected' : 'Unavailable'
  const statuses = [
    { label: 'AI model', value: 'Ready', note: 'Model status is not reported by this API', icon: Cpu, tone: 'ready' },
    { label: 'Camera service', value: cameraValue, note: 'Backend camera status', icon: Camera, tone: cameraTone },
    { label: 'Backend service', value: backendValue, note: 'Dashboard API requests', icon: Server, tone: backendAvailable === true ? 'ready' : 'offline' },
  ]

  return (
    <section className="dashboard-panel system-status-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Backend status</p>
          <h2>System status</h2>
        </div>
      </div>
      <div className="system-status-list">
        {statuses.map(({ label, value, note, icon: Icon, tone }) => (
          <div className="system-status-item" key={label}>
            <div className="system-status-icon"><Icon size={17} /></div>
            <div>
              <strong>{label}</strong>
              <span>{note}</span>
            </div>
            <span className={`system-status-value ${tone}`}>
              <i />
              {value}
            </span>
          </div>
        ))}
      </div>
    </section>
  )
}

export default SystemStatus
