import { ScanSearch } from 'lucide-react'

function formatConfidence(confidence) {
  const numericConfidence = Number(confidence)
  return Number.isFinite(numericConfidence)
    ? `${(numericConfidence * 100).toFixed(1)}%`
    : 'Unavailable'
}

function formatBoundingBox(boundingBox) {
  if (Array.isArray(boundingBox)) {
    return `[${boundingBox.join(', ')}]`
  }

  if (boundingBox && typeof boundingBox === 'object') {
    return Object.entries(boundingBox)
      .map(([key, value]) => `${key}: ${value}`)
      .join(', ')
  }

  return 'Unavailable'
}

function DetectionResultPanel({
  mediaType,
  inferenceState,
  inferenceMessage,
  imageResult,
  videoResultUrl,
}) {
  const isImageSuccess = mediaType === 'image' && inferenceState === 'success' && imageResult
  const isVideoSuccess = mediaType === 'video' && inferenceState === 'success' && videoResultUrl
  const detections = imageResult?.detections || []

  return (
    <section className="monitoring-panel detection-result-panel">
      <div className="monitoring-panel-heading">
        <div>
          <p className="eyebrow">Inference output</p>
          <h2>Detection results</h2>
        </div>
        <ScanSearch size={18} />
      </div>
      {inferenceState === 'processing' && (
        <div className="detection-empty-state" role="status">
          <div className="empty-state-icon"><ScanSearch size={21} /></div>
          <strong>Inference in progress</strong>
          <p>Detection results will appear when processing is complete.</p>
        </div>
      )}
      {inferenceState === 'error' && (
        <div className="detection-empty-state" role="alert">
          <div className="empty-state-icon"><ScanSearch size={21} /></div>
          <strong>Inference failed</strong>
          <p>{inferenceMessage || 'The backend could not process this file.'}</p>
        </div>
      )}
      {inferenceState === 'idle' && (
        <div className="detection-empty-state">
          <div className="empty-state-icon"><ScanSearch size={21} /></div>
          <strong>No detection results yet</strong>
          <p>Run inference on an image or video to see the result here.</p>
        </div>
      )}
      {isVideoSuccess && (
        <div className="detection-empty-state">
          <div className="empty-state-icon"><ScanSearch size={21} /></div>
          <strong>Video inference complete</strong>
          <p>The annotated video is available for playback and download.</p>
        </div>
      )}
      {isImageSuccess && (
        <>
          <div className="detection-summary" aria-label="Detection summary">
            <div>
              <span>Total detections</span>
              <strong>{imageResult.total_detections ?? detections.length}</strong>
            </div>
            <div>
              <span>Inference time</span>
              <strong>
                {imageResult.processing_time_ms != null
                  ? `${imageResult.processing_time_ms} ms`
                  : 'Unavailable'}
              </strong>
            </div>
          </div>
          <div className="detection-fields">
            <div>
              <span>Image dimensions</span>
              <strong>
                {imageResult.image_width != null && imageResult.image_height != null
                  ? `${imageResult.image_width} × ${imageResult.image_height}`
                  : 'Unavailable'}
              </strong>
            </div>
            <div>
              <span>Device</span>
              <strong>{imageResult.device || 'Unavailable'}</strong>
            </div>
          </div>
          {detections.length > 0 ? (
            <div className="detection-fields" aria-label="Detected objects">
              {detections.map((detection, index) => (
                <div key={`${detection.class_id ?? detection.class_name}-${index}`}>
                  <span>Detected class</span>
                  <strong>{detection.class_name || 'Unknown class'}</strong>
                  <span>Confidence</span>
                  <strong>{formatConfidence(detection.confidence)}</strong>
                  <span>Bounding box</span>
                  <strong>{formatBoundingBox(detection.bounding_box)}</strong>
                </div>
              ))}
            </div>
          ) : (
            <div className="detection-empty-state">
              <div className="empty-state-icon"><ScanSearch size={21} /></div>
              <strong>No detections found</strong>
              <p>The image was processed successfully, but no supported hazards were detected.</p>
            </div>
          )}
        </>
      )}
    </section>
  )
}

export default DetectionResultPanel
