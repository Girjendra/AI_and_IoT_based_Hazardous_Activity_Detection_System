import { Camera, CircleStop, Play, VideoOff } from 'lucide-react'
import { useState } from 'react'
import DetectionResultPanel from './DetectionResultPanel'
import MonitoringStatus from './MonitoringStatus'

function CameraMonitor() {
  const [cameraIndex, setCameraIndex] = useState('0')
  const [cameraRequested, setCameraRequested] = useState(false)

  const handleStart = () => {
    setCameraRequested(true)
  }

  const handleStop = () => {
    setCameraRequested(false)
  }

  return (
    <div className="monitoring-workspace">
      <section className="monitoring-panel camera-preview-panel">
        <div className="monitoring-panel-heading">
          <div>
            <p className="eyebrow">OpenCV camera interface</p>
            <h2>Live camera preview</h2>
          </div>
          <span className="pending-badge"><i />Backend pending</span>
        </div>
        <div className="camera-preview">
          <div className="camera-empty-state">
            <div className="camera-empty-icon">
              <VideoOff size={28} />
            </div>
            <strong>No live camera feed</strong>
            <p>Connect the Flask camera endpoint to begin monitoring.</p>
          </div>
          <span className="preview-label">Camera {cameraIndex} · Preview unavailable</span>
        </div>
        <div className="camera-controls">
          <label className="select-control">
            <span>Camera index</span>
            <select
              value={cameraIndex}
              onChange={(event) => {
                setCameraIndex(event.target.value)
                setCameraRequested(false)
              }}
            >
              <option value="0">Camera 0</option>
              <option value="1">Camera 1</option>
            </select>
          </label>
          <div className="control-actions">
            <button className="monitoring-primary-action" type="button" onClick={handleStart}>
              <Play size={15} fill="currentColor" /> Start camera
            </button>
            <button
              className="monitoring-secondary-action"
              type="button"
              onClick={handleStop}
              disabled={!cameraRequested}
            >
              <CircleStop size={15} /> Stop camera
            </button>
          </div>
        </div>
        <p className="control-disclaimer">
          <Camera size={14} /> Controls are enabled for UI testing only. Backend integration is pending.
        </p>
      </section>

      <div className="monitoring-side-column">
        <MonitoringStatus cameraIndex={cameraIndex} cameraRequested={cameraRequested} />
        <DetectionResultPanel />
      </div>
    </div>
  )
}

export default CameraMonitor
