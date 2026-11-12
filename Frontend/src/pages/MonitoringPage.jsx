import { Activity } from 'lucide-react'
import PagePlaceholder from '../components/PagePlaceholder'

function MonitoringPage() {
  return (
    <PagePlaceholder
      icon={Activity}
      label="Live operations"
      title="Live monitoring is coming next."
      description="This workspace will provide a focused view of active safety observations and future real-time updates."
    />
  )
}

export default MonitoringPage
