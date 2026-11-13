import { ArrowRight, Play, RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import DashboardKpiCard from '../components/dashboard/DashboardKpiCard'
import HazardDistributionChart from '../components/dashboard/HazardDistributionChart'
import RecentIncidents from '../components/dashboard/RecentIncidents'
import SystemStatus from '../components/dashboard/SystemStatus'
import { fetchAlerts, fetchAlertSummary } from '../api/alerts'
import { fetchCameraStatus } from '../api/camera'
import { fetchSensorStatus } from '../api/iot'
import { hazardDistribution } from '../data/dashboardDemoData'

const createInitialServiceState = () => ({
  summary: { loading: true, error: '' },
  alerts: { loading: true, error: '' },
  iot: { loading: true, error: '' },
  camera: { loading: true, error: '' },
})

function DashboardPage() {
  const [dashboardData, setDashboardData] = useState(null)
  const [serviceState, setServiceState] = useState(createInitialServiceState)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    setServiceState(createInitialServiceState())
    setDashboardData(null)

    Promise.allSettled([
      fetchAlertSummary({ signal: controller.signal }),
      fetchAlerts({ signal: controller.signal }),
      fetchSensorStatus({ signal: controller.signal }),
      fetchCameraStatus({ signal: controller.signal }),
    ])
      .then((results) => {
        if (controller.signal.aborted) {
          return
        }

        const data = {
          summary: null,
          alerts: [],
          devices: [],
          camera: null,
        }
        const nextServiceState = createInitialServiceState()
        const dataKeys = ['summary', 'alerts', 'iot', 'camera']

        results.forEach((result, index) => {
          const key = dataKeys[index]
          if (result.status === 'fulfilled') {
            nextServiceState[key] = { loading: false, error: '' }
            if (key === 'summary') data.summary = result.value.data || {}
            if (key === 'alerts') data.alerts = result.value.data?.alerts || []
            if (key === 'iot') data.devices = result.value.data?.devices || []
            if (key === 'camera') data.camera = result.value.data || {}
          } else {
            nextServiceState[key] = {
              loading: false,
              error: result.reason?.message || 'Service request failed',
            }
          }
        })

        setDashboardData(data)
        setServiceState(nextServiceState)
      })

    return () => controller.abort()
  }, [refreshKey])

  const summary = dashboardData?.summary
  const alerts = dashboardData?.alerts || []
  const availableDevices = (dashboardData?.devices || []).filter((device) => device.online === true).length
  const cameraRunning = !serviceState.camera.error && dashboardData?.camera?.running === true
  const loading = Object.values(serviceState).some((service) => service.loading)
  const backendSettled = Object.values(serviceState).every((service) => !service.loading)
  const backendAvailable = backendSettled
    ? Object.values(serviceState).some((service) => !service.error)
    : null

  const formatTimestamp = (value) => {
    if (!value) {
      return 'Not available'
    }
    const date = new Date(value)
    return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
  }

  const formatConfidence = (value) => {
    if (typeof value !== 'number') {
      return 'No confidence'
    }
    return `${(value * 100).toFixed(1)}%`
  }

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

  const dashboardKpis = [
    {
      id: 'total-detections',
      label: 'Total Detections',
      value: '1,284',
      description: 'Demo count for this week',
      icon: 'scan',
      live: false,
    },
    {
      id: 'active-alerts',
      label: 'Active Alerts',
      value: summary?.active ?? '—',
      description: serviceState.summary.error ? 'Alert summary unavailable' : 'Current backend alert records',
      icon: 'alert',
      link: '/incidents',
      live: true,
    },
    {
      id: 'critical-incidents',
      label: 'Critical Incidents',
      value: summary?.by_severity?.CRITICAL ?? '—',
      description: serviceState.summary.error ? 'Alert summary unavailable' : 'Backend critical alert records',
      icon: 'critical',
      link: '/incidents',
      live: true,
    },
    {
      id: 'available-devices',
      label: 'Available Devices',
      value: serviceState.iot.error ? '—' : dashboardData ? availableDevices : '—',
      description: serviceState.iot.error ? 'IoT status unavailable' : 'IoT devices currently online',
      icon: 'devices',
      link: '/devices',
      live: true,
    },
    {
      id: 'camera-status',
      label: 'Camera Status',
      value: serviceState.camera.error ? 'Unavailable' : dashboardData ? (cameraRunning ? 'Running' : 'Stopped') : '—',
      description: serviceState.camera.error ? 'Camera status unavailable' : 'Backend camera service status',
      icon: 'camera',
      link: '/monitoring',
      live: true,
    },
  ]

  return (
    <div className="dashboard-overview">
      <section className="dashboard-intro">
        <div>
          <p className="eyebrow">Overview · backend-connected workspace</p>
          <h2>Safety at a glance.</h2>
          <p>
            Review current alert, device, and camera status. Historical hazard
            distribution remains sample data until analytics are available.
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
            onClick={() => setRefreshKey((current) => current + 1)}
            disabled={loading}
          >
            <RefreshCw className={loading ? 'loading-icon' : ''} size={15} /> Refresh
          </button>
        </div>
      </section>

      {loading && <div className="alert-state">Loading dashboard services…</div>}

      <div className="kpi-grid">
        {dashboardKpis.map((kpi) => (
          <DashboardKpiCard key={kpi.id} kpi={kpi} />
        ))}
      </div>

      <div className="dashboard-main-grid">
        <HazardDistributionChart data={hazardDistribution} />
        <SystemStatus
          cameraRunning={dashboardData && !serviceState.camera.error ? cameraRunning : null}
          backendAvailable={backendAvailable}
        />
      </div>

      <RecentIncidents
        incidents={recentIncidents}
        live
        loading={serviceState.alerts.loading}
        error={serviceState.alerts.error}
      />
    </div>
  )
}

export default DashboardPage
