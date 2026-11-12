import { Boxes } from 'lucide-react'
import PagePlaceholder from '../components/PagePlaceholder'

function DevicesPage() {
  return (
    <PagePlaceholder
      icon={Boxes}
      label="Connected equipment"
      title="Devices and sensors are coming next."
      description="This workspace will provide visibility into connected cameras, IoT equipment, and sensor health."
    />
  )
}

export default DevicesPage
