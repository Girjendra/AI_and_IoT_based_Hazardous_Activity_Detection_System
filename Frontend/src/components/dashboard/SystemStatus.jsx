import { Camera, Cpu, Radio, Server } from 'lucide-react'

function SystemStatus({ camera, backend, source }) {
  const cameraValue = camera.loading
    ? 'Checking'
    : camera.error
      ? 'Unavailable'
      : camera.running ? 'Running' : 'Stopped'
  const cameraTone = camera.loading ? 'unknown' : camera.running && !camera.error ? 'ready' : 'offline'

  const backendValue = backend.loading
    ? 'Checking'
    : backend.error ? 'Unavailable' : 'Available'
  const backendTone = backend.loading ? 'unknown' : backend.error ? 'offline' : 'ready'

  let sourceValue = 'Unknown'
  let sourceTone = 'unknown'
  if (source.loading) {
    sourceValue = 'Checking'
  } else if (source.error) {
    sourceValue = 'Unavailable'
    sourceTone = 'offline'
  } else if (source.data?.mode === 'esp32_pending') {
    sourceValue = 'Waiting for ESP32'
  } else if (source.data?.source === 'esp32') {
    sourceValue = 'ESP32 connected'
    sourceTone = 'ready'
  } else if (source.data?.source === 'simulated') {
    sourceValue = 'Simulator active'
    sourceTone = 'ready'
  } else if (source.data?.source === 'offline') {
    sourceValue = 'Offline'
    sourceTone = 'offline'
  }

  const statuses = [
    {
      label: 'Flask API',
      value: backendValue,
      note: backend.error
        ? `${backend.error}${backend.lastSuccessfulAt ? ` Last success: ${new Date(backend.lastSuccessfulAt).toLocaleString()}.` : ''}`
        : 'Health endpoint availability',
      icon: Server,
      tone: backendTone,
    },
    {
      label: 'Camera service',
      value: cameraValue,
      note: camera.error || 'Capture session status',
      icon: Camera,
      tone: cameraTone,
    },
    {
      label: 'AI model',
      value: 'Not reported',
      note: 'Backend does not expose model readiness',
      icon: Cpu,
      tone: 'unknown',
    },
    {
      label: 'IoT source',
      value: sourceValue,
      note: source.error || 'Backend source-manager state',
      icon: Radio,
      tone: sourceTone,
    },
  ]

  return (
    <section className="dashboard-panel system-status-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Individual service status</p>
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
