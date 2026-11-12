import { useState } from 'react'
import MonitoringTabs from '../components/monitoring/MonitoringTabs'
import CameraMonitor from '../components/monitoring/CameraMonitor'
import TestMediaMonitor from '../components/monitoring/TestMediaMonitor'

function MonitoringPage() {
  const [activeTab, setActiveTab] = useState('camera')

  return (
    <div className="monitoring-page">
      <section className="monitoring-intro">
        <div>
          <p className="eyebrow">Safety observation workspace</p>
          <h2>Monitor with clarity.</h2>
          <p>
            Use a connected camera or prepare local test media for future AI
            inference.
          </p>
        </div>
        <span className="demo-workspace-badge">Flask camera service</span>
      </section>

      <MonitoringTabs
        activeTab={activeTab}
        onChange={setActiveTab}
      />
      {activeTab === 'camera' ? (
        <CameraMonitor />
      ) : (
        <TestMediaMonitor />
      )}
    </div>
  )
}

export default MonitoringPage
