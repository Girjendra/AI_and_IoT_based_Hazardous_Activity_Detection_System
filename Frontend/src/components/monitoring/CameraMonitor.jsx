import { Camera, CircleStop, LoaderCircle, Play, VideoOff } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { cameraStreamUrl, fetchCameraStatus, fetchLatestCameraDetections, startCamera, stopCamera } from '../../api/camera'
import DetectionResultPanel from './DetectionResultPanel'
import MonitoringStatus from './MonitoringStatus'

const stoppedStatus = {
  running: false,
  camera_index: null,
  resolution: null,
  processing_fps: 0,
}

function CameraMonitor() {
  const [cameraIndex, setCameraIndex] = useState('0')
  const [cameraStatus, setCameraStatus] = useState(stoppedStatus)
  const [cameraStatusUpdatedAt, setCameraStatusUpdatedAt] = useState(null)
  const [backendConnection, setBackendConnection] = useState('loading')
  const [isOperating, setIsOperating] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')
  const [streamError, setStreamError] = useState('')
  const [streamLoaded, setStreamLoaded] = useState(false)
  const [streamVersion, setStreamVersion] = useState(0)
  const [latestDetectionEvent, setLatestDetectionEvent] = useState(null)
  const [detectionLoading, setDetectionLoading] = useState(false)
  const [detectionError, setDetectionError] = useState('')
  const [detectionUpdatedAt, setDetectionUpdatedAt] = useState(null)

  const updateStatus = useCallback(async (signal) => {
    try {
      const response = await fetchCameraStatus({ signal })
      setCameraStatus(response.data)
      setCameraStatusUpdatedAt(new Date())
      setBackendConnection('connected')
      setErrorMessage('')
      return response.data
    } catch (error) {
      if (error.name !== 'AbortError') {
        setBackendConnection('disconnected')
        setErrorMessage(error.message)
      }
      return null
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    let inFlight = false
    let timer
    const pollStatus = async () => {
      if (!active || inFlight) return
      inFlight = true
      await updateStatus(controller.signal)
      inFlight = false
      if (active && !controller.signal.aborted) {
        timer = window.setTimeout(pollStatus, 2000)
      }
    }
    pollStatus()

    return () => {
      active = false
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [updateStatus])

  useEffect(() => {
    if (!cameraStatus.running) {
      setStreamLoaded(false)
      setStreamError('')
    }
  }, [cameraStatus.running])

  useEffect(() => {
    if (!cameraStatus.running) {
      setLatestDetectionEvent(null)
      setDetectionLoading(false)
      setDetectionError('')
      return undefined
    }

    const controller = new AbortController()
    let active = true
    let timeoutId
    setLatestDetectionEvent(null)
    setDetectionLoading(true)
    setDetectionError('')

    const pollLatestDetections = async () => {
      try {
        const response = await fetchLatestCameraDetections({ signal: controller.signal })
        if (!active) return
        setLatestDetectionEvent(response.data)
        setDetectionUpdatedAt(new Date())
        setDetectionLoading(false)
        setDetectionError('')
      } catch (error) {
        if (!active || error.name === 'AbortError') return
        if (error.message === 'No live camera detection event is available.') {
          setDetectionLoading(true)
          setDetectionError('')
        } else {
          setDetectionLoading(false)
          setDetectionError(error.message)
        }
      } finally {
        if (active && !controller.signal.aborted) {
          timeoutId = window.setTimeout(pollLatestDetections, 2000)
        }
      }
    }

    pollLatestDetections()

    return () => {
      active = false
      controller.abort()
      window.clearTimeout(timeoutId)
    }
  }, [cameraStatus.running, cameraStatus.camera_index])

  const handleStart = async () => {
    setIsOperating(true)
    setErrorMessage('')
    setStreamError('')
    setStreamLoaded(false)
    setLatestDetectionEvent(null)
    setDetectionLoading(true)
    setDetectionError('')
    try {
      const response = await startCamera(Number(cameraIndex))
      setCameraStatus(response.data)
      setCameraStatusUpdatedAt(new Date())
      setStreamVersion((version) => version + 1)
    } catch (error) {
      setErrorMessage(error.message)
      setDetectionLoading(false)
      await updateStatus()
    } finally {
      setIsOperating(false)
    }
  }

  const handleStop = async () => {
    setIsOperating(true)
    setErrorMessage('')
    try {
      const response = await stopCamera()
      setCameraStatus(response.data)
      setCameraStatusUpdatedAt(new Date())
    } catch (error) {
      setErrorMessage(error.message)
      await updateStatus()
    } finally {
      setIsOperating(false)
    }
  }

  const isRunning = cameraStatus.running
  const cameraLabel = cameraStatus.camera_index ?? cameraIndex
  const streamSource = `${cameraStreamUrl}?session=${streamVersion}`
  const backendUnavailable = backendConnection === 'disconnected'
  const statusLabel = backendUnavailable
    ? 'Backend unavailable'
    : backendConnection === 'loading'
      ? 'Checking backend'
      : isRunning
        ? 'Live'
        : 'Stopped'

  return (
    <div className="monitoring-workspace">
      <section className="monitoring-panel camera-preview-panel">
        <div className="monitoring-panel-heading">
          <div>
            <p className="eyebrow">OpenCV camera interface</p>
            <h2>Live camera preview</h2>
          </div>
          <span className={`pending-badge ${isRunning && !backendUnavailable ? 'connected-badge' : ''}`}><i />{statusLabel}</span>
        </div>
        <div className="camera-preview">
          {isRunning ? (
            <>
              {!streamLoaded && !streamError && (
                <div className="camera-empty-state">
                  <LoaderCircle className="loading-icon" size={28} />
                  <strong>Connecting to camera feed</strong>
                  <p>Waiting for the annotated MJPEG stream.</p>
                </div>
              )}
              {streamError ? (
                <div className="camera-empty-state">
                  <div className="camera-empty-icon"><VideoOff size={28} /></div>
                  <strong>Camera feed unavailable</strong>
                  <p>{streamError}</p>
                </div>
              ) : (
                <img
                  className={`camera-stream ${streamLoaded ? 'is-loaded' : ''}`}
                  src={streamSource}
                  alt={`Live annotated feed from camera ${cameraLabel}`}
                  onLoad={() => setStreamLoaded(true)}
                  onError={() => {
                    setStreamLoaded(false)
                    setStreamError('The camera stream could not be loaded.')
                  }}
                />
              )}
            </>
          ) : (
            <div className="camera-empty-state">
              <div className="camera-empty-icon"><VideoOff size={28} /></div>
              <strong>No live camera feed</strong>
              <p>{errorMessage || 'Start a camera to begin monitoring.'}</p>
            </div>
          )}
          <span className="preview-label">Camera {cameraLabel}{isRunning ? ' · Live feed' : ' · Stopped'}</span>
        </div>
        <div className="camera-controls">
          <label className="select-control">
            <span>Camera index</span>
            <select
              value={cameraIndex}
              disabled={isOperating || isRunning}
              onChange={(event) => {
                setCameraIndex(event.target.value)
                setErrorMessage('')
              }}
            >
              <option value="0">Camera 0</option>
              <option value="1">Camera 1</option>
            </select>
          </label>
          <div className="control-actions">
            <button className="monitoring-primary-action" type="button" onClick={handleStart} disabled={isOperating || isRunning}>
              <Play size={15} fill="currentColor" /> {isOperating ? 'Starting...' : 'Start camera'}
            </button>
            <button
              className="monitoring-secondary-action"
              type="button"
              onClick={handleStop}
              disabled={isOperating || !isRunning}
            >
              <CircleStop size={15} /> {isOperating ? 'Stopping...' : 'Stop camera'}
            </button>
          </div>
        </div>
        <p className="control-disclaimer" role={errorMessage ? 'alert' : undefined}>
          <Camera size={14} /> {errorMessage || 'Live frames are provided by the Flask camera service.'}
        </p>
      </section>

      <div className="monitoring-side-column">
        <MonitoringStatus
          cameraIndex={cameraIndex}
          cameraStatus={cameraStatus}
          backendConnection={backendConnection}
          lastUpdatedAt={cameraStatusUpdatedAt}
        />
        <DetectionResultPanel
          mode="live-camera"
          liveEvent={latestDetectionEvent}
          liveActive={cameraStatus.running}
          liveLoading={detectionLoading}
          liveError={detectionError}
          lastUpdatedAt={detectionUpdatedAt}
        />
      </div>
    </div>
  )
}

export default CameraMonitor
