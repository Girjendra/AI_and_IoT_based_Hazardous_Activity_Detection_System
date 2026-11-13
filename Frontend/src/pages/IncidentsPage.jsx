import {
  AlertTriangle,
  CheckCircle2,
  Clock3,
  RefreshCw,
  ShieldAlert,
  X,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { fetchAlert, fetchAlerts, fetchAlertSummary } from '../api/alerts'

function IncidentsPage() {
  const [statusFilter, setStatusFilter] = useState('all')
  const [severityFilter, setSeverityFilter] = useState('all')
  const [alerts, setAlerts] = useState([])
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [selectedAlertId, setSelectedAlertId] = useState(null)
  const [selectedAlert, setSelectedAlert] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    const isRefresh = refreshKey > 0
    setLoading(!isRefresh)
    setRefreshing(isRefresh)
    setError('')

    Promise.all([
      fetchAlertSummary({ signal: controller.signal }),
      fetchAlerts({
        status: statusFilter,
        severity: severityFilter,
        signal: controller.signal,
      }),
    ])
      .then(([summaryResponse, alertsResponse]) => {
        setSummary(summaryResponse.data)
        setAlerts(alertsResponse.data?.alerts || [])
      })
      .catch((requestError) => {
        if (requestError.name !== 'AbortError') {
          setError(requestError.message)
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false)
          setRefreshing(false)
        }
      })

    return () => controller.abort()
  }, [refreshKey, statusFilter, severityFilter])

  useEffect(() => {
    if (!selectedAlertId) {
      setSelectedAlert(null)
      return undefined
    }

    const controller = new AbortController()
    setDetailLoading(true)
    setDetailError('')
    fetchAlert(selectedAlertId, { signal: controller.signal })
      .then((response) => setSelectedAlert(response.data))
      .catch((requestError) => {
        if (requestError.name !== 'AbortError') {
          setDetailError(requestError.message)
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setDetailLoading(false)
        }
      })

    return () => controller.abort()
  }, [selectedAlertId])

  const formatTimestamp = (value) => {
    if (!value) {
      return 'Not available'
    }
    const date = new Date(value)
    return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
  }

  const severityClass = (severity) => severity?.toLowerCase() || 'unknown'

  const renderSummaryValue = (value) => (typeof value === 'number' ? value : 0)

  return (
    <div className="incidents-page">
      <section className="incidents-intro">
        <div>
          <p className="eyebrow">Backend alert records</p>
          <h2>Alerts &amp; incidents</h2>
          <p>Review alerts returned by the safety decision pipeline. Data is fetched on load and on manual refresh.</p>
        </div>
        <button
          className="secondary-action"
          type="button"
          onClick={() => setRefreshKey((current) => current + 1)}
          disabled={loading || refreshing}
        >
          <RefreshCw className={refreshing ? 'loading-icon' : ''} size={15} />
          Refresh
        </button>
      </section>

      <section className="alert-summary-grid" aria-label="Alert summary">
        <div className="alert-summary-card">
          <span>Total alerts</span>
          <strong>{renderSummaryValue(summary?.total)}</strong>
          <ShieldAlert size={18} />
        </div>
        <div className="alert-summary-card">
          <span>Active</span>
          <strong>{renderSummaryValue(summary?.active)}</strong>
          <AlertTriangle size={18} />
        </div>
        <div className="alert-summary-card">
          <span>Resolved</span>
          <strong>{renderSummaryValue(summary?.resolved)}</strong>
          <CheckCircle2 size={18} />
        </div>
        <div className="alert-summary-card">
          <span>Critical</span>
          <strong>{renderSummaryValue(summary?.by_severity?.CRITICAL)}</strong>
          <Clock3 size={18} />
        </div>
      </section>

      <section className="incidents-panel dashboard-panel">
        <div className="incidents-toolbar">
          <div className="filter-group" aria-label="Alert status filter">
            {[
              ['all', 'All'],
              ['active', 'Active'],
              ['resolved', 'Resolved'],
            ].map(([value, label]) => (
              <button
                className={`filter-button ${statusFilter === value ? 'active' : ''}`}
                key={value}
                type="button"
                onClick={() => setStatusFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <label className="alert-select">
            <span>Severity</span>
            <select value={severityFilter} onChange={(event) => setSeverityFilter(event.target.value)}>
              <option value="all">All severities</option>
              <option value="WARNING">WARNING</option>
              <option value="CRITICAL">CRITICAL</option>
            </select>
          </label>
        </div>

        {loading && <div className="alert-state">Loading alerts…</div>}
        {!loading && error && (
          <div className="alert-state alert-state-error" role="alert">
            <AlertTriangle size={18} />
            <span>{error}</span>
            <button className="secondary-action" type="button" onClick={() => setRefreshKey((current) => current + 1)}>
              Try again
            </button>
          </div>
        )}
        {!loading && !error && alerts.length === 0 && (
          <div className="alert-state">
            <CheckCircle2 size={20} />
            <span>No alerts match the selected filters.</span>
          </div>
        )}
        {!loading && !error && alerts.length > 0 && (
          <div className="alert-list">
            {alerts.map((alert) => (
              <button
                className="alert-list-row"
                key={alert.alert_id}
                type="button"
                onClick={() => setSelectedAlertId(alert.alert_id)}
              >
                <span className={`severity-badge ${severityClass(alert.severity)}`}>{alert.severity}</span>
                <span className="alert-list-main">
                  <strong>{alert.hazard || 'Unnamed hazard'}</strong>
                  <small>{alert.source || 'Unknown source'} · {alert.source_id || 'No source ID'}</small>
                </span>
                <span className={`alert-status ${alert.status}`}>{alert.status}</span>
                <span className="alert-list-time">{formatTimestamp(alert.last_seen_at)}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      {selectedAlertId && (
        <div className="alert-detail-panel dashboard-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">Alert details</p>
              <h2>{selectedAlert?.hazard || 'Loading alert'}</h2>
            </div>
            <button className="icon-action" type="button" onClick={() => setSelectedAlertId(null)} aria-label="Close alert details">
              <X size={17} />
            </button>
          </div>
          {detailLoading && <div className="alert-state">Loading alert details…</div>}
          {!detailLoading && detailError && <div className="alert-state alert-state-error" role="alert">{detailError}</div>}
          {!detailLoading && !detailError && selectedAlert && (
            <dl className="alert-detail-grid">
              <div><dt>Severity</dt><dd><span className={`severity-badge ${severityClass(selectedAlert.severity)}`}>{selectedAlert.severity}</span></dd></div>
              <div><dt>Status</dt><dd><span className={`alert-status ${selectedAlert.status}`}>{selectedAlert.status}</span></dd></div>
              <div><dt>Source</dt><dd>{selectedAlert.source || 'Not available'}</dd></div>
              <div><dt>Source ID / device</dt><dd>{selectedAlert.source_id || selectedAlert.device_id || 'Not available'}</dd></div>
              <div><dt>Created</dt><dd>{formatTimestamp(selectedAlert.created_at)}</dd></div>
              <div><dt>Last seen</dt><dd>{formatTimestamp(selectedAlert.last_seen_at)}</dd></div>
              <div><dt>Occurrences</dt><dd>{selectedAlert.occurrence_count ?? 0}</dd></div>
              <div className="alert-detail-wide"><dt>Reason</dt><dd>{selectedAlert.reason || 'Not available'}</dd></div>
            </dl>
          )}
        </div>
      )}
    </div>
  )
}

export default IncidentsPage
