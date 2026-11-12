import { ScanSearch } from 'lucide-react'

function DetectionResultPanel() {
  return (
    <section className="monitoring-panel detection-result-panel">
      <div className="monitoring-panel-heading">
        <div>
          <p className="eyebrow">Inference output</p>
          <h2>Detection results</h2>
        </div>
        <ScanSearch size={18} />
      </div>
      <div className="detection-empty-state">
        <div className="empty-state-icon"><ScanSearch size={21} /></div>
        <strong>No detection results yet</strong>
        <p>Results will appear here after backend inference is connected.</p>
      </div>
      <div className="detection-summary" aria-label="Detection summary">
        <div><span>Total detections</span><strong>—</strong></div>
        <div><span>Inference time</span><strong>—</strong></div>
      </div>
      <div className="detection-fields">
        <div><span>Detected class</span><strong>—</strong></div>
        <div><span>Confidence</span><strong>—</strong></div>
        <div><span>Bounding box</span><strong>—</strong></div>
      </div>
    </section>
  )
}

export default DetectionResultPanel
