import { AlertTriangle } from 'lucide-react'
import PagePlaceholder from '../components/PagePlaceholder'

function IncidentsPage() {
  return (
    <PagePlaceholder
      icon={AlertTriangle}
      label="Event management"
      title="Alerts and incidents will live here."
      description="This workspace will help teams review detected events, prioritize response, and keep an incident history."
    />
  )
}

export default IncidentsPage
