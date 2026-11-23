import {
  Boxes,
  CheckCircle2,
  CircleAlert,
  Droplets,
  Flame,
  RefreshCw,
  Thermometer,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import {
  connectIoTESP32,
  fetchIoTSourceStatus,
  fetchLatestSensorReadings,
  fetchSensorStatus,
  startIoTSimulator,
  stopIoTSimulator,
} from '../api/iot'

function sensorStatusFromReading(reading) {
  const values = reading?.readings || {}
  const receivedAt = reading?.received_at || reading?.timestamp || null
  const statusFor = (value, valid, message = null) => ({
    state: !valid ? 'unavailable' : message ? 'error' : 'available',
    value: valid ? value : null,
    last_valid_at: valid ? receivedAt : null,
    current_reading_available: valid,
    message,
  })
  const rawAdc = values.mq2?.raw_adc
  const mq2Valid = Number.isInteger(rawAdc) && rawAdc >= 0 && rawAdc <= 4095
  const dht = values.dht22 || {}
  const temperature = dht.temperature_c
  const humidity = dht.humidity_percent
  return {
    mq2: statusFor(rawAdc, mq2Valid, rawAdc === 0
      ? 'MQ-2 ADC is at zero; inspect its signal and power path. This does not confirm physical disconnection.'
      : null),
    temperature: statusFor(temperature, typeof temperature === 'number' && Number.isFinite(temperature)),
    humidity: statusFor(humidity, typeof humidity === 'number' && Number.isFinite(humidity)),
    flame: statusFor(values.flame?.detected, typeof values.flame?.detected === 'boolean'),
  }
}

function DevicesPage() {
  const [devices, setDevices] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [sourceStatus, setSourceStatus] = useState(null)
  const [sourceError, setSourceError] = useState('')
  const [serviceErrors, setServiceErrors] = useState({})
  const [lastSuccess, setLastSuccess] = useState({})
  const [sourceAction, setSourceAction] = useState('')
  const [sourceFeedback, setSourceFeedback] = useState(null)
  const refreshRef = useRef(() => {})

  const sensorStateLabel = (sensor) => ({
    available: 'Data Available',
    unavailable: 'Sensor Unavailable',
    error: 'Sensor Error',
    stale: 'Stale Reading',
  })[sensor?.state] || 'Sensor Unavailable'

  const sensorCondition = (name, value, state) => {
    if (state !== 'available') return ''
    if (name === 'mq2') return value <= 1599 ? 'Normal' : value <= 2999 ? 'Warning' : 'Critical'
    if (name === 'temperature') return value < 40 ? 'Normal' : value < 50 ? 'Warning' : 'Critical'
    if (name === 'humidity') return value < 30 || value > 70 ? 'Warning' : 'Normal'
    if (name === 'flame') return value ? 'Critical' : 'Normal'
    return ''
  }

  const sensorReadingStatus = (sensors, name, value) => {
    const sensor = sensors?.[name]
    const condition = sensorCondition(name, value, sensor?.state)
    return (
      <>
        <small className={'sensor-data-status ' + (sensor?.state || 'unavailable')}>
          {sensorStateLabel(sensor)}{condition ? ' - ' + condition : ''}
        </small>
        <small>
          {sensor?.last_valid_at
            ? 'Last valid: ' + formatTimestamp(sensor.last_valid_at)
            : 'No valid reading recorded'}
        </small>
        {sensor?.message && <small>{sensor.message}</small>}
      </>
    )
  }

  useEffect(() => {
    let active = true
    let inFlight = false
    let manualRefreshPending = false
    let hasAttempted = false
    let controller

    const loadDevices = async (manual = false) => {
      if (!active) {
        return
      }
      if (inFlight) {
        manualRefreshPending = manualRefreshPending || manual
        return
      }

      inFlight = true
      controller = new AbortController()
      if (!hasAttempted) {
        setLoading(true)
      }
      if (manual) {
        setRefreshing(true)
      }

      try {
        const [readingsResult, statusResult, sourceResult] = await Promise.allSettled([
          fetchLatestSensorReadings({ signal: controller.signal }),
          fetchSensorStatus({ signal: controller.signal }),
          fetchIoTSourceStatus({ signal: controller.signal }),
        ])
        if (!active) {
          return
        }
        const readings = readingsResult.status === 'fulfilled'
          ? readingsResult.value.data?.readings || [] : []
        const statuses = statusResult.status === 'fulfilled'
          ? statusResult.value.data?.devices || [] : []
        if (sourceResult.status === 'fulfilled') {
          setSourceStatus(sourceResult.value.data)
          setSourceError('')
          setLastSuccess((current) => ({ ...current, source: new Date() }))
        } else {
          setSourceError(sourceResult.reason.message)
        }
        if (readingsResult.status === 'fulfilled') {
          setLastSuccess((current) => ({ ...current, readings: new Date() }))
        }
        if (statusResult.status === 'fulfilled') {
          setLastSuccess((current) => ({ ...current, status: new Date() }))
        }
        setServiceErrors({
          readings: readingsResult.status === 'rejected' ? readingsResult.reason.message : '',
          status: statusResult.status === 'rejected' ? statusResult.reason.message : '',
        })
        const statusByDevice = new Map(statuses.map((status) => [status.device_id, status]))
        const readingByDevice = new Map(readings.map((reading) => [reading.device_id, reading]))
        const deviceIds = [...new Set([...readingByDevice.keys(), ...statusByDevice.keys()])]

        if (readingsResult.status === 'fulfilled' || statusResult.status === 'fulfilled') {
          setDevices(deviceIds.map((deviceId) => {
          const reading = readingByDevice.get(deviceId)
          const status = statusByDevice.get(deviceId)
          const latestReading = reading || status?.latest_reading
          const hasOnlineStatus = status && typeof status.online === 'boolean'
          return {
            deviceId,
            source: reading?.source || status?.source || latestReading?.source,
            status: !hasOnlineStatus
              ? 'unavailable'
              : status.online === true
                ? 'available'
                : 'stale',
            reading: latestReading,
              sensors: status?.sensors || sensorStatusFromReading(latestReading),
            lastSeen: reading?.timestamp || latestReading?.timestamp || status?.last_seen,
          }
          }))
        }
        setError(readingsResult.status === 'rejected' && statusResult.status === 'rejected'
          ? readingsResult.reason.message || statusResult.reason.message
          : '')
      } catch (requestError) {
        if (active && requestError.name !== 'AbortError') {
          setError(requestError.message)
        }
      } finally {
        inFlight = false
        hasAttempted = true
        if (active) {
          setLoading(false)
          setRefreshing(false)
          if (manualRefreshPending) {
            manualRefreshPending = false
            window.setTimeout(() => loadDevices(true), 0)
          }
        }
      }
    }

    refreshRef.current = () => loadDevices(true)
    loadDevices()
    const intervalId = window.setInterval(() => loadDevices(), 2000)

    return () => {
      active = false
      window.clearInterval(intervalId)
      controller?.abort()
      refreshRef.current = () => {}
    }
  }, [])

  const formatTimestamp = (value) => {
    if (!value) {
      return 'Not available'
    }
    const date = new Date(value)
    return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
  }

  const formatValue = (value, suffix = '') => (
    value === undefined || value === null ? '—' : `${value}${suffix}`
  )

  const statusLabel = {
    available: 'Online',
    stale: 'Offline',
    unavailable: 'Status unavailable',
  }

  const sourceLabel = (source) => {
    if (source === 'simulated') {
      return 'SIMULATED'
    }
    if (source === 'esp32') {
      return 'ESP32'
    }
    return 'UNKNOWN'
  }

  const runSourceAction = async (action, request) => {
    setSourceAction(action)
    setSourceFeedback(null)
    try {
      const response = await request()
      setSourceFeedback({ type: 'success', message: response.message })
      refreshRef.current()
    } catch (requestError) {
      setSourceFeedback({ type: 'error', message: requestError.message })
      refreshRef.current()
    } finally {
      setSourceAction('')
    }
  }

  const currentSource = sourceStatus?.source || 'offline'
  const simulatorRunning = sourceStatus?.simulator?.running === true
  const externalSimulatorActivity = sourceStatus?.simulator?.external_activity === true
  const esp32Connected = sourceStatus?.esp32?.connected === true
  const esp32Pending = sourceStatus?.mode === 'esp32_pending'
  const sourceControlsDisabled = Boolean(sourceAction) || !sourceStatus

  return (
    <div className="devices-page">
      <section className="devices-intro">
        <div>
          <p className="eyebrow">Connected equipment</p>
          <h2>Devices &amp; sensors</h2>
          <p>Review recent sensor data and per-sensor freshness. Reading status cannot prove physical disconnection; a zero MQ-2 ADC is flagged for signal-path inspection.</p>
        </div>
        <button
          className="secondary-action"
          type="button"
          onClick={() => refreshRef.current()}
          disabled={loading || refreshing}
        >
          <RefreshCw className={refreshing ? 'loading-icon' : ''} size={15} />
          Refresh
        </button>
      </section>

      <section className="iot-source-panel dashboard-panel" aria-label="IoT Data Source">
        <div className="iot-source-heading">
          <div>
            <p className="eyebrow">Sensor input</p>
            <h3>IoT Data Source</h3>
          </div>
          <span className={`iot-source-badge ${currentSource}`}>
            {currentSource === 'esp32' ? 'ESP32' : currentSource === 'simulated' ? 'SIMULATED' : 'OFFLINE'}
          </span>
        </div>

        <div className="iot-source-status-grid">
          <div>
            <span>Simulator</span>
            <strong>{simulatorRunning ? 'Running' : externalSimulatorActivity ? 'Terminal readings detected' : 'Stopped'}</strong>
          </div>
          <div>
            <span>ESP32</span>
            <strong>{esp32Connected ? 'Connected' : esp32Pending ? 'Waiting for readings' : 'Disconnected'}</strong>
          </div>
          <div>
            <span>Last received reading</span>
            <strong>{formatTimestamp(sourceStatus?.last_received_at)}</strong>
          </div>
        </div>

        <div className="iot-source-actions">
          <button
            className="secondary-action"
            type="button"
            onClick={() => runSourceAction('start', startIoTSimulator)}
            disabled={sourceControlsDisabled || simulatorRunning || externalSimulatorActivity || esp32Connected}
          >
            {sourceAction === 'start' ? 'Starting…' : 'Start Simulator'}
          </button>
          <button
            className="secondary-action"
            type="button"
            onClick={() => runSourceAction('stop', stopIoTSimulator)}
            disabled={sourceControlsDisabled || !simulatorRunning}
          >
            {sourceAction === 'stop' ? 'Stopping…' : 'Stop Simulator'}
          </button>
          <button
            className="secondary-action"
            type="button"
            onClick={() => runSourceAction('connect', connectIoTESP32)}
            disabled={sourceControlsDisabled || esp32Connected || esp32Pending}
          >
            {sourceAction === 'connect' ? 'Connecting…' : 'Connect ESP32'}
          </button>
        </div>

        {sourceError && <div className="iot-source-message error" role="alert">Source status unavailable: {sourceError}</div>}
        {externalSimulatorActivity && (
          <div className="iot-source-message" role="status">
            The backend does not manage terminal-launched simulator processes. Stop one from its terminal before starting the managed simulator.
          </div>
        )}
        {sourceFeedback && (
          <div className={`iot-source-message ${sourceFeedback.type}`} role={sourceFeedback.type === 'error' ? 'alert' : 'status'}>
            {sourceFeedback.message}
          </div>
        )}
      </section>

      {loading && <div className="devices-state">Loading sensor readings…</div>}
      {!loading && Object.values(serviceErrors).some(Boolean) && (
        <div className="devices-state devices-state-error" role="status">
          One or more sensor services failed to update. Showing the latest successfully retrieved data.
          {Object.entries(serviceErrors).filter(([, message]) => message).map(([service, message]) => (
            <span key={service}> {service}: {message}</span>
          ))}
          {Object.values(lastSuccess).some(Boolean) && (
            <span> Last success: {formatTimestamp(Object.values(lastSuccess).filter(Boolean).sort((a, b) => b - a)[0].toISOString())}.</span>
          )}
        </div>
      )}
      {!loading && error && devices.length === 0 && (
        <div className="devices-state devices-state-error" role="alert">
          <CircleAlert size={18} />
          <span>{error}</span>
          <button className="secondary-action" type="button" onClick={() => refreshRef.current()}>
            Try again
          </button>
        </div>
      )}
      {!loading && !error && devices.length === 0 && (
        <div className="devices-state">
          <Boxes size={22} />
          <span>No sensor readings are available yet.</span>
        </div>
      )}
      {!loading && devices.length > 0 && (
        <section className="device-grid" aria-label="Connected devices">
          {devices.map((device) => {
            const values = device.reading?.readings
            const latestSensorValues = {
              mq2: device.sensors?.mq2?.value ?? values?.mq2?.raw_adc,
              temperature: device.sensors?.temperature?.value ?? values?.dht22?.temperature_c,
              humidity: device.sensors?.humidity?.value ?? values?.dht22?.humidity_percent,
              flame: device.sensors?.flame?.value ?? values?.flame?.detected,
            }
            return (
              <article className="device-card dashboard-panel" key={device.deviceId}>
                <div className="device-card-heading">
                  <div className="device-title">
                    <span className="device-icon"><Boxes size={17} /></span>
                    <div>
                      <h3>{device.deviceId}</h3>
                      <span className="device-source">{sourceLabel(device.source)} source</span>
                    </div>
                  </div>
                  <span className={`device-status ${device.status}`}>
                    {device.status === 'available' ? <CheckCircle2 size={13} /> : <CircleAlert size={13} />}
                    {statusLabel[device.status]}
                  </span>
                </div>

                <div className="sensor-reading-grid">
                  <div className="sensor-reading">
                    <span><Boxes size={14} /> MQ-2 raw ADC</span>
                    <strong>{formatValue(latestSensorValues.mq2)}</strong>
                    {sensorReadingStatus(device.sensors, 'mq2', latestSensorValues.mq2)}
                  </div>
                  <div className="sensor-reading">
                    <span><Thermometer size={14} /> Temperature</span>
                    <strong>{formatValue(latestSensorValues.temperature, ' °C')}</strong>
                    {sensorReadingStatus(device.sensors, 'temperature', latestSensorValues.temperature)}
                  </div>
                  <div className="sensor-reading">
                    <span><Droplets size={14} /> Humidity</span>
                    <strong>{formatValue(latestSensorValues.humidity, ' %')}</strong>
                    {sensorReadingStatus(device.sensors, 'humidity', latestSensorValues.humidity)}
                  </div>
                  <div className="sensor-reading">
                    <span><Flame size={14} /> Flame sensor</span>
                    <strong className={values?.flame?.detected ? 'sensor-danger' : 'sensor-clear'}>
                      {latestSensorValues.flame === true ? 'Detected' : latestSensorValues.flame === false ? 'Clear' : '—'}
                    </strong>
                    {sensorReadingStatus(device.sensors, 'flame', latestSensorValues.flame)}
                  </div>
                </div>

                <div className="device-last-seen">
                  Last reading <strong>{formatTimestamp(device.lastSeen)}</strong>
                </div>
              </article>
            )
          })}
        </section>
      )}
    </div>
  )
}

export default DevicesPage
