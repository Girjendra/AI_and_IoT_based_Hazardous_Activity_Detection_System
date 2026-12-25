import { ArrowRight, Play, RefreshCw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import DashboardKpiCard from '../components/dashboard/DashboardKpiCard'
import HazardDistributionChart from '../components/dashboard/HazardDistributionChart'
import RecentIncidents from '../components/dashboard/RecentIncidents'
import SystemStatus from '../components/dashboard/SystemStatus'
import { fetchAlerts, fetchAlertSummary } from '../api/alerts'
import { fetchCameraStatus, fetchPersistedDetectionSummary } from '../api/camera'
import { fetchIoTSourceStatus, fetchSensorStatus } from '../api/iot'
import { useBackendHealth } from '../api/BackendHealthContext'

export const DASHBOARD_REFRESH_INTERVAL_MS = 2_000
const DASHBOARD_REQUEST_TIMEOUT_MS = 8_000

const createInitialServiceState = () => ({
  summary: { loading: true, error: '', lastSuccessfulAt: null },
  alerts: { loading: true, error: '', lastSuccessfulAt: null },
  iot: { loading: true, error: '', lastSuccessfulAt: null },
  camera: { loading: true, error: '', lastSuccessfulAt: null },
  detections: { loading: true, error: '', lastSuccessfulAt: null },
  source: { loading: true, error: '', lastSuccessfulAt: null },
  health: { loading: true, error: '', lastSuccessfulAt: null },
})

const createInitialDashboardData = () => ({
  summary: null,
  alerts: [],
  devices: [],
  camera: null,
  detectionSummary: null,
  source: null,
  health: null,
})

function formatTimestamp(value) {
  if (!value) return 'Not available'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function formatCount(value, fallback = 'Unavailable') {
  return Number.isSafeInteger(value) && value >= 0 ? value.toLocaleString() : fallback
}

function formatConfidence(value) {
  return typeof value === 'number' && Number.isFinite(value)
    ? `${(value * 100).toFixed(1)}%`
    : 'No confidence'
}

function serviceFailureMessage(service) {
  if (!service.error) return ''
  if (!service.lastSuccessfulAt) return 'Update failed; no successful data is available yet.'
  return `Update failed; showing stale data from ${formatTimestamp(service.lastSuccessfulAt.toISOString())}.`
}

function describeServiceData(description, ...services) {
  const failureMessages = services.map(serviceFailureMessage).filter(Boolean)
  return failureMessages.length ? `${description} ${failureMessages.join(' ')}` : description
}

function DashboardPage() {
  const [dashboardData, setDashboardData] = useState(createInitialDashboardData)
  const [serviceState, setServiceState] = useState(createInitialServiceState)
  const [refreshing, setRefreshing] = useState(false)
  const refreshRef = useRef(() => {})
  const backendHealth = useBackendHealth()

  useEffect(() => {
    let active = true
    let inFlight = false
    let hasLoaded = false
    let controller

    const loadDashboard = async () => {
      if (!active || inFlight) return
      inFlight = true
      controller = new AbortController()
      const timeoutId = window.setTimeout(() => controller.abort(), DASHBOARD_REQUEST_TIMEOUT_MS)
      setRefreshing(true)
      if (!hasLoaded) {
        setServiceState(createInitialServiceState())
      }

      const requests = [
        ['summary', fetchAlertSummary],
        ['alerts', fetchAlerts],
        ['iot', fetchSensorStatus],
        ['camera', fetchCameraStatus],
        ['detections', fetchPersistedDetectionSummary],
        ['source', fetchIoTSourceStatus],
      ]
      const results = await Promise.allSettled(
        requests.map(async ([, request]) => ({
          payload: await request({ signal: controller.signal }),
          lastSuccessfulAt: new Date(),
        })),
      )
      window.clearTimeout(timeoutId)

      if (active) {
        setDashboardData((previous) => {
          const next = { ...previous }
          results.forEach((result, index) => {
            if (result.status !== 'fulfilled') return
            const [key] = requests[index]
            const payload = result.value.payload
            if (key === 'summary') next.summary = payload.data || {}
            if (key === 'alerts') next.alerts = Array.isArray(payload.data?.alerts) ? payload.data.alerts : []
            if (key === 'iot') next.devices = Array.isArray(payload.data?.devices) ? payload.data.devices : []
            if (key === 'camera') next.camera = payload.data || {}
            if (key === 'detections') next.detectionSummary = payload.data || {}
            if (key === 'source') next.source = payload.data || {}
          })
          return next
        })

        setServiceState((previous) => Object.fromEntries(requests.map(([key], index) => {
          const result = results[index]
          const previousService = previous[key] || { lastSuccessfulAt: null }
          return [key, {
            loading: false,
            error: result.status === 'rejected'
              ? result.reason?.name === 'AbortError'
                ? 'Request timed out'
                : result.reason?.message || 'Service request failed'
              : '',
            lastSuccessfulAt: result.status === 'fulfilled'
              ? result.value.lastSuccessfulAt
              : previousService.lastSuccessfulAt,
          }]
        })))
        hasLoaded = true
      }

      inFlight = false
      if (active) setRefreshing(false)
    }

    refreshRef.current = loadDashboard
    loadDashboard()
    const intervalId = window.setInterval(loadDashboard, DASHBOARD_REFRESH_INTERVAL_MS)
    const historyCleared = () => loadDashboard()
    window.addEventListener('ai-detection-history-cleared', historyCleared)

    return () => {
      active = false
      window.clearInterval(intervalId)
      window.removeEventListener('ai-detection-history-cleared', historyCleared)
      controller?.abort()
      refreshRef.current = () => {}
    }
  }, [])

  const summary = dashboardData.summary
  const backendService = {
    loading: backendHealth.status === 'loading',
    error: backendHealth.status === 'disconnected' ? backendHealth.error : '',
    lastSuccessfulAt: backendHealth.lastSuccessfulAt,
  }
  const alerts = dashboardData.alerts
  const availableDevices = dashboardData.devices.filter((device) => device.online === true).length
  const activeCriticalCount = serviceState.alerts.error && !serviceState.alerts.lastSuccessfulAt
    ? null
    : alerts.filter((alert) => alert.status === 'active' && alert.severity === 'CRITICAL').length
  const allCriticalCount = summary?.by_severity?.CRITICAL
  const byClass = Array.isArray(dashboardData.detectionSummary?.by_class)
    ? dashboardData.detectionSummary.by_class.map((entry) => ({
      name: entry.class_name || `Class ${entry.class_id ?? 'unknown'}`,
      detections: entry.count,
    }))
    : []

  const recentIncidents = alerts
    .slice()
    .sort((left, right) => new Date(right.last_seen_at || 0) - new Date(left.last_seen_at || 0))
    .slice(0, 4)
    .map((alert) => ({
      id: alert.alert_id,
      hazard: alert.hazard || 'Unnamed hazard',
      confidence: formatConfidence(alert.confidence),
      timestamp: formatTimestamp(alert.last_seen_at),
      severity: alert.severity || 'UNKNOWN',
      status: alert.status || 'unknown',
    }))

  const unavailableValue = (service) => (service.error ? 'Unavailable' : '—')
  const dashboardKpis = [
    {
      id: 'total-detections',
      label: 'Persisted Detections',
      value: serviceState.detections.loading ? '—' : formatCount(
        dashboardData.detectionSummary?.persisted_detection_count,
        unavailableValue(serviceState.detections),
      ),
      description: describeServiceData(
        'Stored detection instances; events may be dropped if persistence is overloaded.',
        serviceState.detections,
      ),
      sourceLabel: 'Persisted AI event data',
      icon: 'scan',
    },
    {
      id: 'total-alert-records',
      label: 'Total Alert Records',
      value: serviceState.summary.loading ? '—' : formatCount(summary?.total, unavailableValue(serviceState.summary)),
      description: describeServiceData(
        'Grouped alert records, including resolved records.',
        serviceState.summary,
      ),
      sourceLabel: 'SQLite alert summary',
      icon: 'alert',
      link: '/incidents',
    },
    {
      id: 'active-alerts',
      label: 'Active Alerts',
      value: serviceState.summary.loading ? '—' : formatCount(summary?.active, unavailableValue(serviceState.summary)),
      description: describeServiceData(
        'Currently active grouped alert records.',
        serviceState.summary,
      ),
      sourceLabel: 'SQLite alert summary',
      icon: 'critical',
      link: '/incidents',
    },
    {
      id: 'critical-alerts',
      label: 'Critical Alerts (all statuses)',
      value: serviceState.summary.loading
        ? '—'
        : formatCount(allCriticalCount, unavailableValue(serviceState.summary)),
      description: describeServiceData(
        activeCriticalCount === null
          ? 'Includes resolved records; active count unavailable.'
          : `${formatCount(activeCriticalCount)} active; total includes resolved records.`,
        serviceState.summary,
        serviceState.alerts,
      ),
      sourceLabel: 'Grouped alert records',
      icon: 'alert',
      link: '/incidents',
    },
    {
      id: 'available-devices',
      label: 'Online Devices',
      value: serviceState.iot.loading ? '—' : formatCount(
        availableDevices,
        unavailableValue(serviceState.iot),
      ),
      description: describeServiceData(
        'Devices with a fresh reading from the selected active source.',
        serviceState.iot,
      ),
      sourceLabel: 'IoT status API',
      icon: 'devices',
      link: '/devices',
    },
    {
      id: 'camera-status',
      label: 'Camera Status',
      value: serviceState.camera.loading
        ? 'Checking'
        : serviceState.camera.error && dashboardData.camera === null
          ? 'Unavailable'
          : dashboardData.camera?.running === true ? 'Running' : 'Stopped',
      description: describeServiceData(
        serviceState.camera.error ? 'Last known camera capture-session state.' : 'Current camera capture-session state.',
        serviceState.camera,
      ),
      sourceLabel: 'Camera service',
      icon: 'camera',
      link: '/monitoring',
    },
  ]

  return (
    <div className="dashboard-overview">
      <section className="dashboard-intro">
        <div>
          <p className="eyebrow">Overview · backend-connected workspace</p>
          <h2>Safety at a glance.</h2>
          <p>Current alert, persisted detection, device, camera and source status.</p>
          <p className="dashboard-updated">
            Refreshes every {DASHBOARD_REFRESH_INTERVAL_MS / 1000} seconds. Failed services retain their last successful data and show its timestamp.
          </p>
        </div>
        <div className="dashboard-actions">
          <Link className="primary-action" to="/monitoring">
            <Play size={15} fill="currentColor" /> Start monitoring
          </Link>
          <Link className="secondary-action" to="/incidents">
            View alerts <ArrowRight size={15} />
          </Link>
          <button
            className="secondary-action"
            type="button"
            onClick={() => refreshRef.current()}
            disabled={refreshing}
          >
            <RefreshCw className={refreshing ? 'loading-icon' : ''} size={15} />
            {refreshing ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>
      </section>

      <div className="kpi-grid">
        {dashboardKpis.map((kpi) => (
          <DashboardKpiCard key={kpi.id} kpi={kpi} />
        ))}
      </div>

      <div className="dashboard-main-grid">
        <HazardDistributionChart
          data={byClass}
          loading={serviceState.detections.loading}
          error={serviceState.detections.error}
          staleMessage={serviceFailureMessage(serviceState.detections)}
        />
        <SystemStatus
          camera={{ ...serviceState.camera, running: dashboardData.camera?.running === true }}
          backend={backendService}
          source={{ ...serviceState.source, data: dashboardData.source }}
        />
      </div>

      {serviceState.alerts.error && serviceState.alerts.lastSuccessfulAt && (
        <p className="dashboard-updated" role="status">
          {serviceFailureMessage(serviceState.alerts)}
        </p>
      )}
      <RecentIncidents
        incidents={recentIncidents}
        loading={serviceState.alerts.loading}
        error={serviceState.alerts.lastSuccessfulAt ? '' : serviceState.alerts.error}
      />
    </div>
  )
}

export default DashboardPage
