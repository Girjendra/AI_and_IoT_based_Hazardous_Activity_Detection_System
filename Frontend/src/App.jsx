import { useEffect, useState } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import DashboardLayout from './components/DashboardLayout'
import DashboardPage from './pages/DashboardPage'
import DevicesPage from './pages/DevicesPage'
import IncidentsPage from './pages/IncidentsPage'
import MonitoringPage from './pages/MonitoringPage'
import DetectionHistoryPage from './pages/DetectionHistoryPage'
import { BackendHealthProvider } from './api/BackendHealthContext'

const THEME_STORAGE_KEY = 'hazard-dashboard-theme'

function getInitialTheme() {
  const savedTheme = localStorage.getItem(THEME_STORAGE_KEY)
  return savedTheme === 'light' || savedTheme === 'dark' ? savedTheme : 'dark'
}

function App() {
  const [theme, setTheme] = useState(getInitialTheme)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem(THEME_STORAGE_KEY, theme)
  }, [theme])

  const toggleTheme = () => {
    setTheme((currentTheme) => (currentTheme === 'dark' ? 'light' : 'dark'))
  }

  return (
    <BackendHealthProvider>
      <DashboardLayout theme={theme} onToggleTheme={toggleTheme}>
        <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/monitoring" element={<MonitoringPage />} />
        <Route path="/detection-history" element={<DetectionHistoryPage />} />
        <Route path="/incidents" element={<IncidentsPage />} />
        <Route path="/devices" element={<DevicesPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </DashboardLayout>
    </BackendHealthProvider>
  )
}

export default App
