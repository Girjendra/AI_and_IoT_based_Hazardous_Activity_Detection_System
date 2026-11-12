import Sidebar from './Sidebar'
import Header from './Header'

function DashboardLayout({ children, theme, onToggleTheme }) {
  return (
    <div className="app-shell">
      <Sidebar />
      <div className="app-content">
        <Header theme={theme} onToggleTheme={onToggleTheme} />
        <main className="page-content">{children}</main>
      </div>
    </div>
  )
}

export default DashboardLayout
