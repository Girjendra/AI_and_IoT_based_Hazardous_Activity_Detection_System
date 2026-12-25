import {
  Activity,
  AlertTriangle,
  Boxes,
  History,
  LayoutDashboard,
  ShieldCheck,
} from 'lucide-react'
import { NavLink } from 'react-router-dom'

const navigationItems = [
  { label: 'Dashboard', to: '/', icon: LayoutDashboard },
  { label: 'Live Monitoring', to: '/monitoring', icon: Activity },
  { label: 'AI Detection History', to: '/detection-history', icon: History },
  { label: 'Alerts & Incidents', to: '/incidents', icon: AlertTriangle },
  { label: 'Devices & Sensors', to: '/devices', icon: Boxes },
]

function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">
          <ShieldCheck size={22} strokeWidth={2.2} />
        </div>
        <div>
          <p className="brand-name">SafeSight</p>
          <p className="brand-caption">Industrial safety</p>
        </div>
      </div>

      <div className="sidebar-divider" />
      <p className="nav-heading">Workspace</p>
      <nav className="sidebar-nav" aria-label="Main navigation">
        {navigationItems.map(({ label, to, icon: Icon }) => (
          <NavLink
            key={to}
            className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
            to={to}
            end={to === '/'}
          >
            <Icon size={18} />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-footer">
        <span className="status-dot" />
        <span>System foundation ready</span>
      </div>
    </aside>
  )
}

export default Sidebar
