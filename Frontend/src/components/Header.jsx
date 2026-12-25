import { Moon, Sun } from 'lucide-react'
import { useLocation } from 'react-router-dom'
import BackendStatus from './BackendStatus'

const pageDetails = {
  '/': {
    title: 'Dashboard',
    subtitle: 'A clear overview of your industrial safety environment.',
  },
  '/monitoring': {
    title: 'Live Monitoring',
    subtitle: 'Prepare your workspace for real-time safety observation.',
  },
  '/detection-history': {
    title: 'AI Detection History',
    subtitle: 'Review persistent detections from the live camera service.',
  },
  '/incidents': {
    title: 'Alerts & Incidents',
    subtitle: 'Review backend safety events and incident history.',
  },
  '/devices': {
    title: 'Devices & Sensors',
    subtitle: 'Keep track of connected safety equipment and sensors.',
  },
}

function Header({ theme, onToggleTheme }) {
  const { pathname } = useLocation()
  const details = pageDetails[pathname] || pageDetails['/']
  const isDark = theme === 'dark'

  return (
    <header className="topbar">
      <div>
        <p className="eyebrow">Industrial Safety Platform</p>
        <h1>{details.title}</h1>
        <p className="page-subtitle">{details.subtitle}</p>
      </div>
      <div className="topbar-actions">
        <BackendStatus />
        <button
          className="theme-toggle"
          type="button"
          onClick={onToggleTheme}
          aria-label={`Switch to ${isDark ? 'light' : 'dark'} theme`}
          title={`Switch to ${isDark ? 'light' : 'dark'} theme`}
        >
          {isDark ? <Sun size={18} /> : <Moon size={18} />}
          <span>{isDark ? 'Light mode' : 'Dark mode'}</span>
        </button>
      </div>
    </header>
  )
}

export default Header
