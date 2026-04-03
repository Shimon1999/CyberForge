import { useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'

const STATS = [
  { value: '0', label: 'Environments', cls: '' },
  { value: '0', label: 'Active',       cls: 'active' },
  { value: '0', label: 'Completed',    cls: '' },
  { value: '—', label: 'Exploits Found', cls: 'fire' },
]

export function DashboardPage() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  return (
    <div
      className="cf-grid"
      style={{ minHeight: '100vh', position: 'relative' }}
    >
      {/* Subtle background glow */}
      <div
        className="cf-glow"
        style={{ width: 600, height: 400, background: 'var(--cf-fire)', top: '-20%', right: '-10%', opacity: 0.12, animationDuration: '16s' }}
      />

      {/* ── Navigation ───────────────────────────────────── */}
      <nav className="cf-nav cf-fade" style={{ animationDelay: '0s' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '1.25rem' }}>
          <div className="cf-display" style={{ fontSize: '1.4rem', letterSpacing: '0.01em' }}>
            CYBER<span style={{ color: 'var(--cf-fire)' }}>FORGE</span>
          </div>
          <div style={{ width: 1, height: 18, background: 'var(--cf-border)', marginLeft: 4 }} />
          <div style={{ fontSize: '0.58rem', color: 'var(--cf-text-dim)', letterSpacing: '0.18em', textTransform: 'uppercase' }}>
            CONSOLE
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '1.25rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <div
              style={{
                width: 6, height: 6,
                borderRadius: '50%',
                background: 'var(--cf-ice)',
                boxShadow: '0 0 8px var(--cf-ice)',
              }}
            />
            <span style={{ fontSize: '0.62rem', color: 'var(--cf-text-dim)', letterSpacing: '0.1em', fontFamily: 'IBM Plex Mono, monospace' }}>
              {user?.email}
            </span>
          </div>
          <button
            onClick={logout}
            className="cf-btn cf-btn-ghost"
            style={{ padding: '0.45rem 0.9rem', fontSize: '0.6rem' }}
          >
            SIGN OUT
          </button>
        </div>
      </nav>

      {/* ── Main Content ─────────────────────────────────── */}
      <main style={{ maxWidth: 1100, margin: '0 auto', padding: '3rem 2.5rem' }}>

        {/* Page header */}
        <div
          className="cf-rise"
          style={{
            display: 'flex',
            alignItems: 'flex-end',
            justifyContent: 'space-between',
            marginBottom: '2.5rem',
            animationDelay: '0.05s',
          }}
        >
          <div>
            <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// environment management</div>
            <div className="cf-heading" style={{ fontSize: '2rem', letterSpacing: '0.05em' }}>
              ENVIRONMENTS
            </div>
          </div>
          <button
            className="cf-btn cf-btn-fire"
            style={{ padding: '0.85rem 1.75rem' }}
            onClick={() => navigate('/forge')}
          >
            + FORGE ENVIRONMENT
          </button>
        </div>

        {/* Stat row */}
        <div
          className="cf-rise"
          style={{
            display: 'flex',
            gap: '1px',
            marginBottom: '2.5rem',
            background: 'var(--cf-border)',
            animationDelay: '0.1s',
          }}
        >
          {STATS.map(({ value, label, cls }) => (
            <div key={label} className={`cf-stat-card ${cls}`}>
              <div className="cf-stat-value">{value}</div>
              <div className="cf-stat-label">{label}</div>
            </div>
          ))}
        </div>

        {/* Filter bar (decorative for now) */}
        <div
          className="cf-rise"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '1.5rem',
            marginBottom: '1.5rem',
            animationDelay: '0.15s',
          }}
        >
          {['ALL', 'ACTIVE', 'COMPLETED', 'EXPIRED'].map((filter, i) => (
            <button
              key={filter}
              style={{
                background: 'none',
                border: 'none',
                cursor: 'pointer',
                fontSize: '0.62rem',
                letterSpacing: '0.18em',
                fontFamily: 'IBM Plex Mono, monospace',
                textTransform: 'uppercase',
                color: i === 0 ? 'var(--cf-text)' : 'var(--cf-text-dim)',
                borderBottom: i === 0 ? '1px solid var(--cf-fire)' : '1px solid transparent',
                paddingBottom: '0.25rem',
                transition: 'color 0.15s',
              }}
              onMouseEnter={e => { if (i !== 0) e.currentTarget.style.color = 'var(--cf-text)' }}
              onMouseLeave={e => { if (i !== 0) e.currentTarget.style.color = 'var(--cf-text-dim)' }}
            >
              {filter}
            </button>
          ))}

          <div style={{ flex: 1 }} />

          <span style={{ fontSize: '0.58rem', color: 'var(--cf-text-ghost)', letterSpacing: '0.1em', fontFamily: 'IBM Plex Mono, monospace' }}>
            0 RESULTS
          </span>
        </div>

        {/* Empty state */}
        <div className="cf-rise cf-empty" style={{ animationDelay: '0.2s' }}>
          <div style={{ position: 'relative', zIndex: 1 }}>
            {/* Decorative forge mark */}
            <div
              style={{
                width: 52, height: 52,
                margin: '0 auto 1.75rem',
                border: '1px solid var(--cf-border-warm)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                position: 'relative',
                clipPath: 'polygon(50% 0%, 100% 25%, 100% 75%, 50% 100%, 0% 75%, 0% 25%)',
                background: 'var(--cf-elevated)',
              }}
            >
              <span style={{ fontSize: '1.25rem', color: 'var(--cf-fire)', filter: 'drop-shadow(0 0 6px var(--cf-fire))' }}>
                ⬡
              </span>
            </div>

            <div
              className="cf-heading"
              style={{ fontSize: '1.4rem', letterSpacing: '0.08em', marginBottom: '0.6rem' }}
            >
              NO ENVIRONMENTS FORGED
            </div>

            <p style={{
              fontSize: '0.7rem',
              color: 'var(--cf-text-dim)',
              lineHeight: 1.8,
              maxWidth: 420,
              margin: '0 auto 2rem',
              letterSpacing: '0.04em',
              fontFamily: 'IBM Plex Mono, monospace',
            }}>
              Generate a vulnerable environment to begin security validation.
              Select an application type, choose your OWASP vulnerabilities,
              and CyberForge deploys a live target in under 60 seconds.
            </p>

            <button
              className="cf-btn cf-btn-fire"
              style={{ padding: '0.9rem 2rem', fontSize: '0.75rem' }}
            >
              + FORGE FIRST ENVIRONMENT
            </button>

            <div style={{
              marginTop: '2rem',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '2rem',
            }}>
              {['FINTECH API', 'HEALTHCARE PORTAL', 'E-COMMERCE API'].map(template => (
                <span
                  key={template}
                  style={{
                    fontSize: '0.55rem',
                    letterSpacing: '0.18em',
                    color: 'var(--cf-text-ghost)',
                    textTransform: 'uppercase',
                    fontFamily: 'IBM Plex Mono, monospace',
                    cursor: 'default',
                    transition: 'color 0.2s',
                  }}
                  onMouseEnter={e => (e.currentTarget.style.color = 'var(--cf-text-dim)')}
                  onMouseLeave={e => (e.currentTarget.style.color = 'var(--cf-text-ghost)')}
                >
                  · {template}
                </span>
              ))}
            </div>
          </div>
        </div>

        {/* Bottom status bar */}
        <div
          className="cf-rise"
          style={{
            marginTop: '2rem',
            display: 'flex',
            alignItems: 'center',
            gap: '1.5rem',
            animationDelay: '0.25s',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <div style={{ width: 5, height: 5, borderRadius: '50%', background: 'var(--cf-ice)', boxShadow: '0 0 6px var(--cf-ice)' }} />
            <span style={{ fontSize: '0.56rem', color: 'var(--cf-text-dim)', letterSpacing: '0.15em', textTransform: 'uppercase', fontFamily: 'IBM Plex Mono, monospace' }}>
              PLATFORM ONLINE
            </span>
          </div>
          <div style={{ fontSize: '0.56rem', color: 'var(--cf-text-ghost)', letterSpacing: '0.1em', fontFamily: 'IBM Plex Mono, monospace' }}>
            OWASP API TOP 10 — 2023 COVERAGE
          </div>
          <div style={{ flex: 1 }} />
          <div style={{ fontSize: '0.56rem', color: 'var(--cf-text-ghost)', letterSpacing: '0.1em', fontFamily: 'IBM Plex Mono, monospace' }}>
            v0.1.0-mvp
          </div>
        </div>
      </main>
    </div>
  )
}
