import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

const barColors = ['#43a9e8', '#f4b65d', '#a883ef', '#e86b70', '#42c792', '#e28cbd']

function HazardTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null

  return (
    <div className="chart-tooltip">
      <strong>{label}</strong>
      <span>{payload[0].value} demo detections</span>
    </div>
  )
}

function HazardDistributionChart({ data }) {
  return (
    <section className="dashboard-panel chart-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Demo data · not live</p>
          <h2>Hazard distribution</h2>
        </div>
        <span className="panel-caption">Six trained classes</span>
      </div>
      <div className="chart-legend-note">Detection count by hazard class</div>
      <div className="hazard-chart">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 12, right: 8, left: -18, bottom: 4 }}>
            <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
            <XAxis
              dataKey="name"
              tick={{ fill: 'var(--text-secondary)', fontSize: 11 }}
              tickLine={false}
              axisLine={false}
              interval={0}
              angle={-18}
              textAnchor="end"
              height={52}
            />
            <YAxis
              tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
              tickLine={false}
              axisLine={false}
              allowDecimals={false}
            />
            <Tooltip
              cursor={{ fill: 'var(--chart-cursor)' }}
              content={<HazardTooltip />}
            />
            <Bar dataKey="detections" radius={[5, 5, 0, 0]} maxBarSize={42}>
              {data.map((entry, index) => (
                <Cell key={entry.name} fill={barColors[index % barColors.length]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  )
}

export default HazardDistributionChart
