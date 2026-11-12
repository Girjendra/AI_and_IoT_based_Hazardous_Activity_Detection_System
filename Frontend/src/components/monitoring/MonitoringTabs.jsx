import { Camera, ImageUp } from 'lucide-react'

function MonitoringTabs({ activeTab, onChange }) {
  const tabs = [
    { id: 'camera', label: 'Live Camera', icon: Camera },
    { id: 'media', label: 'Test Media', icon: ImageUp },
  ]

  return (
    <div className="monitoring-tabs" role="tablist" aria-label="Monitoring mode">
      {tabs.map(({ id, label, icon: Icon }) => (
        <button
          className={`monitoring-tab${activeTab === id ? ' active' : ''}`}
          key={id}
          type="button"
          role="tab"
          aria-selected={activeTab === id}
          onClick={() => onChange(id)}
        >
          <Icon size={16} />
          {label}
        </button>
      ))}
    </div>
  )
}

export default MonitoringTabs
