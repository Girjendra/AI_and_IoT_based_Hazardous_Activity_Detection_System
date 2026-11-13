import {
  AlertTriangle,
  Camera,
  CircleAlert,
  Boxes,
  ScanSearch,
} from 'lucide-react'
import { Link } from 'react-router-dom'

const icons = {
  scan: ScanSearch,
  alert: AlertTriangle,
  critical: CircleAlert,
  camera: Camera,
  devices: Boxes,
}

function DashboardKpiCard({ kpi }) {
  const Icon = icons[kpi.icon]
  const content = (
    <>
      <div className="kpi-card-heading">
        <span>{kpi.label}</span>
        <span className="kpi-icon"><Icon size={18} /></span>
      </div>
      <strong>{kpi.value}</strong>
      <p>{kpi.description}</p>
      <span className="demo-label">{kpi.live ? 'Backend data' : 'Demo data'}</span>
    </>
  )

  return kpi.link ? (
    <Link className="dashboard-kpi-card interactive-card" to={kpi.link}>
      {content}
    </Link>
  ) : (
    <article className="dashboard-kpi-card">{content}</article>
  )
}

export default DashboardKpiCard
