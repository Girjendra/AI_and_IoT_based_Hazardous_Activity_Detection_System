import { Camera, Clock3, LoaderCircle, RefreshCw, ScanSearch } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import {
  clearPersistedDetectionHistory,
  fetchDetectionEventHistory,
  fetchLatestPersistedDetectionEvent,
} from '../api/camera'

function formatTimestamp(value) {
  if (!value) return 'Timestamp unavailable'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function formatConfidence(value) {
  return typeof value === 'number' && Number.isFinite(value)
    ? `${(value * 100).toFixed(1)}%`
    : 'Unavailable'
}

function formatBoundingBox(box) {
  if (!box || typeof box !== 'object') return 'Unavailable'
  return ['x1', 'y1', 'x2', 'y2']
    .map((coordinate) => `${coordinate}: ${box[coordinate] ?? '—'}`)
    .join(' · ')
}

function DetectionHistoryPage() {
  const [cameraIndex, setCameraIndex] = useState('all')
  const [limit, setLimit] = useState('100')
  const [events, setEvents] = useState([])
  const [latestEvent, setLatestEvent] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [pollError, setPollError] = useState('')
  const [clearBusy, setClearBusy] = useState(false)
  const [feedback, setFeedback] = useState(null)
  const latestCursorRef = useRef(null)
  const previousCameraFilter = useRef(cameraIndex)
  const pollControllerRef = useRef(null)

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const selectedCamera = cameraIndex === 'all' ? undefined : Number(cameraIndex)
    if (previousCameraFilter.current !== cameraIndex) {
      setEvents([])
      setLatestEvent(null)
      latestCursorRef.current = null
      previousCameraFilter.current = cameraIndex
    }
    setLoading(true)
    setError('')

    Promise.all([
      fetchDetectionEventHistory({
        cameraIndex: selectedCamera,
        limit: Number(limit),
        signal: controller.signal,
      }),
      fetchLatestPersistedDetectionEvent({
        cameraIndex: selectedCamera,
        signal: controller.signal,
      }),
    ])
      .then(([historyResponse, latestResponse]) => {
        if (!active) return
        const nextEvents = historyResponse.data?.events
        if (!Array.isArray(nextEvents)) {
          throw new Error('Detection history endpoint returned an invalid event list')
        }
        setEvents(nextEvents)
        setLatestEvent(latestResponse.data || nextEvents[0] || null)
        latestCursorRef.current = latestResponse.data || nextEvents[0] || null
        setLastUpdated(new Date())
      })
      .catch((requestError) => {
        if (!active || requestError.name === 'AbortError') return
        setError(requestError.message || 'Could not load detection history')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [cameraIndex, limit, refreshKey])

  useEffect(() => {
    let active = true
    let controller
    let timer
    let inFlight = false
    const pollLatest = async () => {
      if (!active || inFlight) return
      inFlight = true
      controller = new AbortController()
      pollControllerRef.current = controller
      try {
        const response = await fetchLatestPersistedDetectionEvent({
          cameraIndex: cameraIndex === 'all' ? undefined : Number(cameraIndex),
          signal: controller.signal,
        })
        if (!active) return
        const event = response.data
        const cursor = latestCursorRef.current
        if (event) {
          const historyResponse = await fetchDetectionEventHistory({
            cameraIndex: cameraIndex === 'all' ? undefined : Number(cameraIndex),
            limit: Number(limit),
            afterTimestamp: cursor?.timestamp,
            signal: controller.signal,
          })
          if (!active) return
          const additions = Array.isArray(historyResponse.data?.events)
            ? historyResponse.data.events : []
          if (additions.length) {
            setEvents((current) => {
              const existingIds = new Set(current.map((item) => item.event_id))
              const combined = [...additions, ...current.filter((item) => !existingIds.has(item.event_id))]
              return combined.slice(0, Number(limit))
            })
            latestCursorRef.current = additions[0]
          }
          setLatestEvent(event)
        }
        setLastUpdated(new Date())
        setPollError('')
      } catch (requestError) {
        if (active && requestError.name !== 'AbortError') {
          setPollError(requestError.message || 'Detection event update failed')
        }
      } finally {
        inFlight = false
        if (active && !controller.signal.aborted) timer = window.setTimeout(pollLatest, 2000)
      }
    }
    timer = window.setTimeout(pollLatest, 2000)
    return () => {
      active = false
      controller?.abort()
      pollControllerRef.current = null
      window.clearTimeout(timer)
    }
  }, [cameraIndex, limit, refreshKey])

  const handleClearHistory = async () => {
    if (!window.confirm('Clear all persisted AI detection events? This removes only stored AI detection events. Alerts and sensor readings will remain.')) return
    setClearBusy(true)
    setFeedback(null)
    try {
      const response = await clearPersistedDetectionHistory()
      pollControllerRef.current?.abort()
      latestCursorRef.current = null
      setEvents([])
      setLatestEvent(null)
      setFeedback({
        type: 'success',
        message: 'Cleared ' + (response.data?.deleted_count ?? 0) + ' persisted detection events. New camera detections may be stored afterward.',
      })
      setPollError('')
      window.dispatchEvent(new Event('ai-detection-history-cleared'))
      setRefreshKey((current) => current + 1)
    } catch (requestError) {
      setFeedback({ type: 'error', message: requestError.message })
    } finally {
      setClearBusy(false)
    }
  }

  const detectionCount = events.reduce(
    (total, event) => total + (Array.isArray(event.detections) ? event.detections.length : 0),
    0,
  )

  return (
    <div className="detection-history-page">
      <section className="incidents-intro detection-history-intro">
        <div>
          <p className="eyebrow">Persistent camera events</p>
          <h2>AI Detection History</h2>
          <p>
            Browse archived live-camera events. The live monitoring panel continues to show
            the current frame separately.
          </p>
        </div>
        <button
          className="secondary-action"
          type="button"
          onClick={() => setRefreshKey((current) => current + 1)}
          disabled={loading}
        >
          <RefreshCw className={loading ? 'loading-icon' : ''} size={15} />
          {loading ? 'Loading…' : 'Refresh'}
        </button>
      </section>

      <section className="detection-history-summary" aria-label="Detection history summary">
        <div className="dashboard-panel detection-history-latest">
          <div className="detection-history-summary-icon"><Clock3 size={17} /></div>
          <div>
            <span>Latest persisted event</span>
            <strong>{latestEvent ? formatTimestamp(latestEvent.timestamp) : 'No archived events'}</strong>
            {latestEvent && (
              <small>
                Camera {latestEvent.camera_index ?? '—'} · {latestEvent.detections?.length ?? 0} detections
              </small>
            )}
          </div>
        </div>
        <div className="dashboard-panel detection-history-count">
          <div className="detection-history-summary-icon"><ScanSearch size={17} /></div>
          <div>
            <span>Events shown</span>
            <strong>{events.length}</strong>
            <small>{detectionCount} detections in this result</small>
          </div>
        </div>
      </section>

      <section className="dashboard-panel detection-history-panel">
        <div className="detection-history-toolbar">
          <div>
            <h3>Archived detections</h3>
            <p>
              {lastUpdated
                ? `Updated ${formatTimestamp(lastUpdated.toISOString())}`
                : 'Events are read from the backend history API.'}
            </p>
          </div>
          <button className="secondary-action" type="button" onClick={handleClearHistory} disabled={clearBusy || loading}>
            {clearBusy ? 'Clearing…' : 'Clear Detection History'}
          </button>
          <div className="detection-history-filters">
            <label className="alert-select">
              <span><Camera size={14} /> Camera</span>
              <select value={cameraIndex} onChange={(event) => setCameraIndex(event.target.value)}>
                <option value="all">All cameras</option>
                <option value="0">Camera 0</option>
                <option value="1">Camera 1</option>
              </select>
            </label>
            <label className="alert-select">
              <span>History limit</span>
              <select value={limit} onChange={(event) => setLimit(event.target.value)}>
                {[25, 50, 100, 250, 500, 1000].map((option) => (
                  <option key={option} value={option}>{option} events</option>
                ))}
              </select>
            </label>
          </div>
        </div>

        {feedback && (
          <div className={`detection-history-state ${feedback.type}`} role={feedback.type === 'error' ? 'alert' : 'status'}>
            {feedback.message}
          </div>
        )}
        {pollError && (
          <div className="detection-history-state error" role="status">
            Update failed. The last successful history is retained{lastUpdated ? ' from ' + formatTimestamp(lastUpdated.toISOString()) : ''}. {pollError}
          </div>
        )}
        {!loading && error && events.length > 0 && (
          <div className="detection-history-state error" role="status">
            History refresh failed. Previously loaded events are retained{lastUpdated ? ' from ' + formatTimestamp(lastUpdated.toISOString()) : ''}. {error}
          </div>
        )}

        {loading && (
          <div className="detection-history-state" role="status">
            <LoaderCircle className="loading-icon" size={24} />
            <strong>Loading detection history</strong>
            <p>Requesting persisted events from the backend.</p>
          </div>
        )}

        {!loading && error && events.length === 0 && (
          <div className="detection-history-state error" role="alert">
            <strong>Detection history unavailable</strong>
            <p>{error}</p>
            <button className="secondary-action" type="button" onClick={() => setRefreshKey((current) => current + 1)}>
              Try again
            </button>
          </div>
        )}

        {!loading && !error && !pollError && events.length === 0 && (
          <div className="detection-history-state" role="status">
            <ScanSearch size={25} />
            <strong>No persisted detections yet</strong>
            <p>Start the live camera and events with detections will appear here.</p>
          </div>
        )}

        {!loading && events.length > 0 && (
          <div className="detection-event-list">
            {events.map((event, eventIndex) => (
              <article className="detection-event-card" key={event.event_id || `${event.timestamp}-${eventIndex}`}>
                <header className="detection-event-heading">
                  <div className="detection-event-tags">
                    <span className="detection-camera-tag">Camera {event.camera_index ?? '—'}</span>
                    {event.frame_sequence != null && <span>Frame {event.frame_sequence}</span>}
                    {event.session_generation != null && <span>Session {event.session_generation}</span>}
                  </div>
                  <time dateTime={event.timestamp}>{formatTimestamp(event.timestamp)}</time>
                </header>
                <div className="detection-event-meta">
                  {event.image_width != null && event.image_height != null && (
                    <span>{event.image_width} × {event.image_height}</span>
                  )}
                  {event.inference_duration_ms != null && <span>{event.inference_duration_ms} ms inference</span>}
                  {event.device && <span>{event.device}</span>}
                </div>
                <div className="detection-event-items">
                  {(Array.isArray(event.detections) ? event.detections : []).map((detection, index) => (
                    <div className="detection-event-item" key={`${detection.class_id ?? detection.class_name}-${index}`}>
                      <div className="detection-event-class">
                        <span>Detected class</span>
                        <strong>{detection.class_name || 'Unknown class'}</strong>
                      </div>
                      <div className="detection-event-confidence">
                        <span>Confidence</span>
                        <strong>{formatConfidence(detection.confidence)}</strong>
                      </div>
                      <div className="detection-event-box">
                        <span>Bounding box</span>
                        <strong>{formatBoundingBox(detection.bounding_box ?? detection.bbox)}</strong>
                      </div>
                    </div>
                  ))}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

export default DetectionHistoryPage
