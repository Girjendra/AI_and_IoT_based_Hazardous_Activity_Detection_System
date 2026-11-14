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
import { fetchLatestSensorReadings, fetchSensorStatus } from '../api/iot'

function DevicesPage() {
  const [devices, setDevices] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const refreshRef = useRef(() => {})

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
        const [readingsResponse, statusResponse] = await Promise.all([
          fetchLatestSensorReadings({ signal: controller.signal }),
          fetchSensorStatus({ signal: controller.signal }),
        ])
        if (!active) {
          return
        }

        const readings = readingsResponse.data?.readings || []
        const statuses = statusResponse.data?.devices || []
        const statusByDevice = new Map(statuses.map((status) => [status.device_id, status]))
        const readingByDevice = new Map(readings.map((reading) => [reading.device_id, reading]))
        const deviceIds = [...new Set([...readingByDevice.keys(), ...statusByDevice.keys()])]

        setDevices(deviceIds.map((deviceId) => {
          const reading = readingByDevice.get(deviceId)
          const status = statusByDevice.get(deviceId)
          const latestReading = reading || status?.latest_reading
          const isComplete = Boolean(
            latestReading
            && latestReading.readings
            && latestReading.readings.mq2
            && latestReading.readings.dht22
            && latestReading.readings.flame,
          )
          const hasOnlineStatus = status && typeof status.online === 'boolean'
          return {
            deviceId,
            source: reading?.source || status?.source || latestReading?.source,
            status: !isComplete || !hasOnlineStatus
              ? 'unavailable'
              : status.online === true
                ? 'available'
                : 'stale',
            reading: latestReading,
            lastSeen: reading?.timestamp || latestReading?.timestamp || status?.last_seen,
          }
        }))
        setError('')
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
    available: 'Available',
    stale: 'Stale',
    unavailable: 'Unavailable',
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

  return (
    <div className="devices-page">
      <section className="devices-intro">
        <div>
          <p className="eyebrow">Connected equipment</p>
          <h2>Devices &amp; sensors</h2>
          <p>Review the latest readings and backend-reported status for connected safety devices.</p>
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

      {loading && <div className="devices-state">Loading sensor readings…</div>}
      {!loading && error && (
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
      {!loading && !error && devices.length > 0 && (
        <section className="device-grid" aria-label="Connected devices">
          {devices.map((device) => {
            const values = device.reading?.readings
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
                    <strong>{formatValue(values?.mq2?.raw_adc)}</strong>
                  </div>
                  <div className="sensor-reading">
                    <span><Thermometer size={14} /> Temperature</span>
                    <strong>{formatValue(values?.dht22?.temperature_c, ' °C')}</strong>
                  </div>
                  <div className="sensor-reading">
                    <span><Droplets size={14} /> Humidity</span>
                    <strong>{formatValue(values?.dht22?.humidity_percent, ' %')}</strong>
                  </div>
                  <div className="sensor-reading">
                    <span><Flame size={14} /> Flame sensor</span>
                    <strong className={values?.flame?.detected ? 'sensor-danger' : 'sensor-clear'}>
                      {values?.flame?.detected === true ? 'Detected' : values?.flame?.detected === false ? 'Clear' : '—'}
                    </strong>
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
