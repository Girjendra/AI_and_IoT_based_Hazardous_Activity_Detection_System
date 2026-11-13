import { ArrowUpRight, ClipboardList } from 'lucide-react'
import { Link } from 'react-router-dom'

function RecentIncidents({ incidents, live = false, loading = false, error = '' }) {
  return (
    <section className="dashboard-panel incidents-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">{live ? 'Backend data · fetched on load and refresh' : 'Demo data · not live'}</p>
          <h2>Recent incidents</h2>
        </div>
        <Link className="view-all-link" to="/incidents">
          View all <ArrowUpRight size={15} />
        </Link>
      </div>
      <div className="incidents-list">
        {loading ? (
          <div className="alert-state">Loading alert records…</div>
        ) : error ? (
          <div className="alert-state alert-state-error" role="alert">
            Unable to load alert records: {error}
          </div>
        ) : incidents.length === 0 ? (
          <div className="alert-state">No alert records are available.</div>
        ) : incidents.map((incident) => (
          <div className="incident-row" key={incident.id}>
            <div className="incident-icon"><ClipboardList size={16} /></div>
            <div className="incident-main">
              <strong>{incident.hazard}</strong>
              <span>{incident.timestamp}</span>
            </div>
            <span className="incident-confidence">{incident.confidence}</span>
            <span className={`severity-badge ${incident.severity.toLowerCase()}`}>
              {incident.severity}
            </span>
            <span className="incident-status">{incident.status}</span>
          </div>
        ))}
      </div>
    </section>
  )
}

export default RecentIncidents
