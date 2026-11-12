import { ArrowUpRight } from 'lucide-react'

function PagePlaceholder({ icon: Icon, label, title, description }) {
  return (
    <section className="placeholder-card">
      <div className="placeholder-icon">
        <Icon size={25} />
      </div>
      <p className="eyebrow">{label}</p>
      <h2>{title}</h2>
      <p>{description}</p>
      <div className="placeholder-note">
        <span>Ready for the next implementation phase</span>
        <ArrowUpRight size={16} />
      </div>
    </section>
  )
}

export default PagePlaceholder
