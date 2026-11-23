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
      <span>{payload[0].value} persisted detections</span>
    </div>
  )
}

function HazardDistributionChart({ data, loading = false, error = '', staleMessage = '' }) {
  return (
    <section className="dashboard-panel chart-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Persisted AI event data</p>
          <h2>Persisted Detections by Class</h2>
        </div>
        <span className="panel-caption">Stored detections by class</span>
      </div>
      <div className="chart-legend-note">Counts of individual detections successfully stored in the database.</div>
      {loading && data.length === 0 ? (
        <div className="alert-state" role="status">Loading persisted detection summary…</div>
      ) : error && data.length === 0 ? (
        <div className="alert-state alert-state-error" role="alert">
          {staleMessage || `Detection summary unavailable: ${error}`}
        </div>
      ) : !error && data.length === 0 ? (
        <div className="alert-state" role="status">No persisted detections are available.</div>
      ) : (
        <>
          {error && (
            <div className="alert-state alert-state-error" role="status">
              {staleMessage || `Detection summary update failed: ${error}`}
            </div>
          )}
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
        </>
      )}
    </section>
  )
}

export default HazardDistributionChart
