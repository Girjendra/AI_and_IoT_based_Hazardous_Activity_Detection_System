import { ArrowRight, Play } from 'lucide-react'
import { Link } from 'react-router-dom'
import DashboardKpiCard from '../components/dashboard/DashboardKpiCard'
import HazardDistributionChart from '../components/dashboard/HazardDistributionChart'
import RecentIncidents from '../components/dashboard/RecentIncidents'
import SystemStatus from '../components/dashboard/SystemStatus'
import {
  dashboardKpis,
  hazardDistribution,
  recentIncidents,
} from '../data/dashboardDemoData'

function DashboardPage() {
  return (
    <div className="dashboard-overview">
      <section className="dashboard-intro">
        <div>
          <p className="eyebrow">Overview · demonstration workspace</p>
          <h2>Safety at a glance.</h2>
          <p>
            Review your detection landscape and prepare for connected safety
            operations. All values on this page are clearly labelled demo data.
          </p>
        </div>
        <div className="dashboard-actions">
          <Link className="primary-action" to="/monitoring">
            <Play size={15} fill="currentColor" /> Start monitoring
          </Link>
          <Link className="secondary-action" to="/incidents">
            View alerts <ArrowRight size={15} />
          </Link>
        </div>
      </section>

      <div className="kpi-grid">
        {dashboardKpis.map((kpi) => (
          <DashboardKpiCard key={kpi.id} kpi={kpi} />
        ))}
      </div>

      <div className="dashboard-main-grid">
        <HazardDistributionChart data={hazardDistribution} />
        <SystemStatus />
      </div>

      <RecentIncidents incidents={recentIncidents} />
    </div>
  )
}

export default DashboardPage
