export const dashboardKpis = [
  {
    id: 'total-detections',
    label: 'Total Detections',
    value: '1,284',
    description: 'Demo count for this week',
    icon: 'scan',
  },
  {
    id: 'active-alerts',
    label: 'Active Alerts',
    value: '08',
    description: 'Demo alerts awaiting review',
    icon: 'alert',
    link: '/incidents',
  },
  {
    id: 'critical-incidents',
    label: 'Critical Incidents',
    value: '03',
    description: 'Demo high-priority events',
    icon: 'critical',
    link: '/incidents',
  },
  {
    id: 'camera-status',
    label: 'Camera Status',
    value: 'Demo',
    description: 'No live connection verified',
    icon: 'camera',
    link: '/devices',
  },
]

export const hazardDistribution = [
  { name: 'Person', detections: 432 },
  { name: 'No Helmet', detections: 218 },
  { name: 'No Vest', detections: 174 },
  { name: 'Fire', detections: 96 },
  { name: 'Smoke', detections: 143 },
  { name: 'Worker Fall', detections: 61 },
]

export const recentIncidents = [
  {
    id: 1,
    hazard: 'No Helmet',
    confidence: '96.4%',
    timestamp: 'Today, 10:42 AM',
    severity: 'High',
    status: 'Under review',
  },
  {
    id: 2,
    hazard: 'Smoke',
    confidence: '91.8%',
    timestamp: 'Today, 09:18 AM',
    severity: 'Medium',
    status: 'Open',
  },
  {
    id: 3,
    hazard: 'Worker Fall',
    confidence: '88.2%',
    timestamp: 'Yesterday, 04:36 PM',
    severity: 'Critical',
    status: 'Escalated',
  },
  {
    id: 4,
    hazard: 'No Vest',
    confidence: '94.7%',
    timestamp: 'Yesterday, 01:05 PM',
    severity: 'Medium',
    status: 'Resolved',
  },
]
