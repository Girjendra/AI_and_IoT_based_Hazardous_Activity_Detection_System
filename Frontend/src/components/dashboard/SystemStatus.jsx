import { Camera, Cpu, Server } from 'lucide-react'

const statuses = [
  { label: 'AI model', value: 'Ready', note: 'UI demonstration only', icon: Cpu, tone: 'ready' },
  { label: 'Camera service', value: 'Demo', note: 'Not connected', icon: Camera, tone: 'demo' },
  { label: 'Backend service', value: 'Not connected', note: 'Awaiting Flask integration', icon: Server, tone: 'offline' },
]

function SystemStatus() {
  return (
    <section className="dashboard-panel system-status-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Demo status · not live</p>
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
