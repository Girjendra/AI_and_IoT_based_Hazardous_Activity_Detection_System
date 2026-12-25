import {
  AlertTriangle,
  CheckCircle2,
  Clock3,
  LoaderCircle,
  RefreshCw,
  ShieldAlert,
  Trash2,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import {
  clearAllAlertHistory,
  clearResolvedAlertHistory,
  deleteAlert as deleteAlertRequest,
  fetchAlert,
  fetchAlerts,
  fetchAlertSummary,
} from '../api/alerts'

function IncidentsPage() {
  const [statusFilter, setStatusFilter] = useState('all')
  const [severityFilter, setSeverityFilter] = useState('all')
  const [alerts, setAlerts] = useState([])
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [summaryError, setSummaryError] = useState('')
  const [lastSuccessful, setLastSuccessful] = useState({ summary: null, alerts: null })
  const refreshRef = useRef(() => {})
  const [selectedAlertId, setSelectedAlertId] = useState(null)
  const [selectedAlert, setSelectedAlert] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [historyAction, setHistoryAction] = useState('')
  const [actionFeedback, setActionFeedback] = useState(null)

  useEffect(() => {
    let active = true
    let inFlight = false
    let manualRefreshPending = false
    let hasAttempted = false
    let controller

    const loadIncidents = async (manual = false) => {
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
        const [summaryResult, alertsResult] = await Promise.allSettled([
          fetchAlertSummary({ signal: controller.signal }),
          fetchAlerts({
            status: statusFilter,
            severity: severityFilter,
            signal: controller.signal,
          }),
        ])
        if (!active) {
          return
        }

        if (summaryResult.status === 'fulfilled') {
          setSummary(summaryResult.value.data)
          setSummaryError('')
          setLastSuccessful((current) => ({ ...current, summary: new Date() }))
        } else if (summaryResult.reason?.name !== 'AbortError') {
          setSummaryError(summaryResult.reason.message)
        }
        if (alertsResult.status === 'fulfilled') {
          const nextAlerts = alertsResult.value.data?.alerts || []
          setAlerts(nextAlerts)
          setSelectedAlert((current) => {
            if (!current) return current
            const updated = nextAlerts.find((alert) => alert.alert_id === current.alert_id)
            return updated ? { ...current, ...updated } : current
          })
          setError('')
          setLastSuccessful((current) => ({ ...current, alerts: new Date() }))
        } else if (alertsResult.reason?.name !== 'AbortError') {
          setError(alertsResult.reason.message)
        }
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
            window.setTimeout(() => loadIncidents(true), 0)
          }
        }
      }
    }

    refreshRef.current = () => loadIncidents(true)
    loadIncidents()
    const intervalId = window.setInterval(() => loadIncidents(), 2000)

    return () => {
      active = false
      window.clearInterval(intervalId)
      controller?.abort()
      refreshRef.current = () => {}
    }
  }, [statusFilter, severityFilter])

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

  const handleDeleteAlert = async (alert) => {
    const hazardName = alert.hazard || 'this incident'
    if (!window.confirm(`Delete ${hazardName} from incident history? This cannot be undone.`)) return

    setHistoryAction(alert.alert_id)
    setActionFeedback(null)
    try {
      await deleteAlertRequest(alert.alert_id)
      setAlerts((current) => current.filter((item) => item.alert_id !== alert.alert_id))
      if (selectedAlertId === alert.alert_id) setSelectedAlertId(null)
      setActionFeedback({ type: 'success', message: 'Incident deleted.' })
      refreshRef.current()
    } catch (requestError) {
      setActionFeedback({ type: 'error', message: requestError.message })
    } finally {
      setHistoryAction('')
    }
  }

  const handleClearResolved = async () => {
    if (!window.confirm('Clear all resolved incidents? Active incidents will be kept.')) return

    setHistoryAction('resolved')
    setActionFeedback(null)
    try {
      const response = await clearResolvedAlertHistory()
      const deletedCount = response.data?.deleted_count ?? 0
      setAlerts((current) => current.filter((alert) => alert.status !== 'resolved'))
      const selectedIsResolved = alerts.some(
        (alert) => alert.alert_id === selectedAlertId && alert.status === 'resolved',
      ) || selectedAlert?.status === 'resolved'
      if (selectedIsResolved) setSelectedAlertId(null)
      setActionFeedback({
        type: 'success',
        message: `Cleared ${deletedCount} resolved incident${deletedCount === 1 ? '' : 's'}.`,
      })
      refreshRef.current()
    } catch (requestError) {
      setActionFeedback({ type: 'error', message: requestError.message })
    } finally {
      setHistoryAction('')
    }
  }

  const handleClearAll = async () => {
    if (!window.confirm('Delete every active and resolved incident? This cannot be undone.')) return
    if (window.prompt('Type DELETE ALL to confirm clearing all incident history.') !== 'DELETE ALL') return

    setHistoryAction('all')
    setActionFeedback(null)
    try {
      const response = await clearAllAlertHistory()
      const deletedCount = response.data?.deleted_count ?? 0
      setAlerts([])
      setSelectedAlertId(null)
      setActionFeedback({
        type: 'success',
        message: `Cleared all history (${deletedCount} incident${deletedCount === 1 ? '' : 's'}).`,
      })
      refreshRef.current()
    } catch (requestError) {
      setActionFeedback({ type: 'error', message: requestError.message })
    } finally {
      setHistoryAction('')
    }
  }

  const deletionDisabled = loading || refreshing || Boolean(historyAction)

  return (
    <div className="incidents-page">
      <section className="incidents-intro">
        <div>
          <p className="eyebrow">Backend alert records</p>
          <h2>Alerts &amp; incidents</h2>
          <p>Review alerts returned by the safety decision pipeline. Data updates automatically while this page is open.</p>
        </div>
        <button
          className="secondary-action"
          type="button"
          onClick={() => refreshRef.current()}
          disabled={loading || refreshing || Boolean(historyAction)}
        >
          <RefreshCw className={refreshing ? 'loading-icon' : ''} size={15} />
          Refresh
        </button>
      </section>

      <section className="alert-summary-grid" aria-label="Alert summary">
        <div className="alert-summary-card">
          <span>Total alerts</span>
          <strong>{summary ? renderSummaryValue(summary.total) : 'Unavailable'}</strong>
          <ShieldAlert size={18} />
        </div>
        <div className="alert-summary-card">
          <span>Active</span>
          <strong>{summary ? renderSummaryValue(summary.active) : 'Unavailable'}</strong>
          <AlertTriangle size={18} />
        </div>
        <div className="alert-summary-card">
          <span>Resolved</span>
          <strong>{summary ? renderSummaryValue(summary.resolved) : 'Unavailable'}</strong>
          <CheckCircle2 size={18} />
        </div>
        <div className="alert-summary-card">
          <span>Critical</span>
          <strong>{summary ? renderSummaryValue(summary.by_severity?.CRITICAL) : 'Unavailable'}</strong>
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
                disabled={Boolean(historyAction)}
              >
                {label}
              </button>
            ))}
          </div>
          <label className="alert-select">
            <span>Severity</span>
            <select
              value={severityFilter}
              onChange={(event) => setSeverityFilter(event.target.value)}
              disabled={Boolean(historyAction)}
            >
              <option value="all">All severities</option>
              <option value="WARNING">WARNING</option>
              <option value="CRITICAL">CRITICAL</option>
            </select>
          </label>
          <div className="incident-history-actions">
            <button
              className="secondary-action"
              type="button"
              onClick={handleClearResolved}
              disabled={deletionDisabled || renderSummaryValue(summary?.resolved) === 0}
            >
              <Trash2 size={15} />
              {historyAction === 'resolved' ? 'Clearing...' : 'Clear Resolved History'}
            </button>
            <button
              className="secondary-action incident-danger-action"
              type="button"
              onClick={handleClearAll}
              disabled={deletionDisabled || renderSummaryValue(summary?.total) === 0}
            >
              <Trash2 size={15} />
              {historyAction === 'all' ? 'Clearing...' : 'Clear All History'}
            </button>
          </div>
        </div>

        {actionFeedback && (
          <div
            className={`alert-action-feedback ${actionFeedback.type === 'error' ? 'alert-state-error' : ''}`}
            role={actionFeedback.type === 'error' ? 'alert' : 'status'}
          >
            {actionFeedback.message}
          </div>
        )}

        {(summaryError || error) && (
          <div className="alert-state alert-state-error" role="status">
            {summaryError && <span>Alert summary update failed: {summaryError}. {lastSuccessful.summary ? 'Showing summary from ' + formatTimestamp(lastSuccessful.summary.toISOString()) + '. ' : 'No successful summary update yet. '}</span>}
            {error && <span>Alert list update failed: {error}. {lastSuccessful.alerts ? 'Showing alerts from ' + formatTimestamp(lastSuccessful.alerts.toISOString()) + '. ' : 'No successful alert update yet. '}</span>}
            <span>Previously loaded data is retained.</span>
          </div>
        )}

        {loading && <div className="alert-state">Loading alerts…</div>}
        {!loading && error && alerts.length === 0 && !lastSuccessful.alerts && (
          <div className="alert-state alert-state-error" role="alert">
            <AlertTriangle size={18} />
            <span>{error}</span>
            <button className="secondary-action" type="button" onClick={() => refreshRef.current()}>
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
        {!loading && alerts.length > 0 && (
          <div className="alert-list">
            {alerts.map((alert) => (
              <div className="alert-list-entry" key={alert.alert_id}>
                <button
                  className="alert-list-row"
                  type="button"
                  onClick={() => setSelectedAlertId(alert.alert_id)}
                  disabled={Boolean(historyAction)}
                >
                <span className={`severity-badge ${severityClass(alert.severity)}`}>{alert.severity}</span>
                <span className="alert-list-main">
                  <strong>{alert.hazard || 'Unnamed hazard'}</strong>
                  <small>{alert.source || 'Unknown source'} · {alert.source_id || 'No source ID'}</small>
                </span>
                <span className={`alert-status ${alert.status}`}>{alert.status}</span>
                <span className="alert-list-time">{formatTimestamp(alert.last_seen_at)}</span>
                </button>
                <button
                  className="icon-action alert-delete-action"
                  type="button"
                  onClick={() => handleDeleteAlert(alert)}
                  disabled={deletionDisabled}
                  aria-label={`Delete ${alert.hazard || 'incident'}`}
                  title="Delete incident"
                >
                  {historyAction === alert.alert_id
                    ? <LoaderCircle className="loading-icon" size={15} />
                    : <Trash2 size={15} />}
                </button>
              </div>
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
