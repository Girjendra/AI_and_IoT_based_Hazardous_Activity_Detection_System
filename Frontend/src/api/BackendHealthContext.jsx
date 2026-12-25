import { createContext, useContext, useEffect, useState } from 'react'
import { fetchBackendHealth } from './backendHealth'

const BackendHealthContext = createContext(null)

export function BackendHealthProvider({ children }) {
  const [health, setHealth] = useState({
    status: 'loading',
    error: '',
    lastSuccessfulAt: null,
    data: null,
  })

  useEffect(() => {
    let active = true
    let inFlight = false
    let controller
    let timeoutId
    const refresh = async () => {
      if (!active || inFlight) return
      inFlight = true
      controller = new AbortController()
      timeoutId = window.setTimeout(() => controller.abort(), 5000)
      try {
        const data = await fetchBackendHealth({ signal: controller.signal })
        if (active) {
          setHealth({ status: 'connected', error: '', lastSuccessfulAt: new Date(), data })
        }
      } catch (error) {
        if (active && error.name !== 'AbortError') {
          setHealth((previous) => ({
            ...previous,
            status: 'disconnected',
            error: error.message,
          }))
        }
      } finally {
        window.clearTimeout(timeoutId)
        inFlight = false
      }
    }
    refresh()
    const intervalId = window.setInterval(refresh, 2000)
    return () => {
      active = false
      window.clearInterval(intervalId)
      window.clearTimeout(timeoutId)
      controller?.abort()
    }
  }, [])

  return (
    <BackendHealthContext.Provider value={health}>
      {children}
    </BackendHealthContext.Provider>
  )
}

export function useBackendHealth() {
  const health = useContext(BackendHealthContext)
  if (!health) throw new Error('useBackendHealth must be used within BackendHealthProvider')
  return health
}
