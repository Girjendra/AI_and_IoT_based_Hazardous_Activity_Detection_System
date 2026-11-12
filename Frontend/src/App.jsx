import { Link, Route, Routes } from 'react-router-dom'

function HomePage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-950 px-6 text-slate-100">
      <section className="w-full max-w-xl rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center shadow-xl">
        <p className="mb-3 text-sm font-medium uppercase tracking-[0.2em] text-cyan-400">
          Industrial Safety
        </p>
        <h1 className="text-3xl font-semibold">Hazard Detection Dashboard</h1>
        <p className="mt-4 text-slate-400">
          The frontend foundation is ready for dashboard features.
        </p>
        <Link
          className="mt-6 inline-flex rounded-lg bg-cyan-500 px-4 py-2 font-medium text-slate-950 transition hover:bg-cyan-400"
          to="/"
        >
          Home
        </Link>
      </section>
    </main>
  )
}

function NotFoundPage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-950 px-6 text-slate-100">
      <section className="text-center">
        <h1 className="text-3xl font-semibold">Page not found</h1>
        <Link className="mt-4 inline-block text-cyan-400 hover:text-cyan-300" to="/">
          Return home
        </Link>
      </section>
    </main>
  )
}

function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}

export default App
