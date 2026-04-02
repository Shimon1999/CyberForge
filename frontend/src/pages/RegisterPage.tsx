import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { authApi } from '../api/auth'
import { useAuth } from '../hooks/useAuth'

const FEATURES = [
  ['GENERATE',   'Unique vulnerable environments from a prompt'],
  ['INJECT',     'All 10 OWASP API vulnerabilities on demand'],
  ['ATTACK',     'Autonomous AI red team agent — black-box only'],
  ['PROVE',      'Exploits mapped to exact source code lines'],
  ['REMEDIATE',  'AI-generated fixes for every finding'],
  ['ISOLATE',    'Ephemeral containers, TTL-controlled teardown'],
]

export function RegisterPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await authApi.register(email, password)
      await login(email, password)
      navigate('/dashboard')
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      setError(detail ?? 'Registration failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div
      className="cf-grid"
      style={{ minHeight: '100vh', display: 'flex', position: 'relative', overflow: 'hidden' }}
    >
      {/* Ambient glow orbs */}
      <div
        className="cf-glow"
        style={{ width: 450, height: 450, background: '#060840', top: '-10%', left: '-12%', animationDelay: '2s' }}
      />
      <div
        className="cf-glow"
        style={{ width: 380, height: 380, background: 'var(--cf-fire)', bottom: '-10%', right: '35%', animationDelay: '0s' }}
      />

      {/* ── Brand Panel ──────────────────────────────────── */}
      <div
        className="cf-fade"
        style={{
          width: '42%',
          padding: '3rem 3rem 2.5rem',
          borderRight: '1px solid var(--cf-border-warm)',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          position: 'relative',
          zIndex: 1,
        }}
      >
        {/* Top: logotype */}
        <div>
          <div className="cf-tag" style={{ marginBottom: '1.25rem' }}>
            // initialize new operator
          </div>

          <div className="cf-display" style={{ fontSize: 'clamp(3rem, 4vw, 5rem)' }}>
            CYBER
            <span style={{ color: 'var(--cf-fire)' }}>FORGE</span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', margin: '1.25rem 0 1.5rem' }}>
            <div style={{ width: 36, height: 2, background: 'var(--cf-fire)' }} />
            <span style={{ fontSize: '0.58rem', letterSpacing: '0.2em', color: 'var(--cf-text-dim)', textTransform: 'uppercase' }}>
              PLATFORM CAPABILITIES
            </span>
          </div>

          <p style={{ fontSize: '0.72rem', color: 'var(--cf-text-dim)', lineHeight: 1.75, maxWidth: 290, letterSpacing: '0.02em', marginBottom: '2rem' }}>
            Join security teams using CyberForge to validate defenses, train operators, and demonstrate impact — in seconds.
          </p>
        </div>

        {/* Middle: features terminal */}
        <div className="cf-terminal" style={{ flexGrow: 1, maxHeight: 280 }}>
          <div style={{ fontSize: '0.55rem', color: 'var(--cf-fire)', letterSpacing: '0.22em', marginBottom: '0.65rem', opacity: 0.7, fontFamily: 'IBM Plex Mono, monospace' }}>
            PLATFORM FEATURES
          </div>
          {FEATURES.map(([key, desc]) => (
            <div className="cf-terminal-row" key={key}>
              <span style={{ color: 'var(--cf-fire)', opacity: 0.4, marginRight: '0.6rem', fontWeight: 600 }}>›</span>
              <span style={{ color: 'var(--cf-text-dim)', marginRight: '0.75rem', opacity: 0.6, minWidth: 80, display: 'inline-block' }}>{key}</span>
              {desc}
            </div>
          ))}
          <div className="cf-terminal-row" style={{ marginTop: '0.25rem' }}>
            <span style={{ color: 'var(--cf-fire)', opacity: 0.4, marginRight: '0.6rem' }}>$</span>
            <span style={{ color: 'var(--cf-text-dim)', opacity: 0.4 }}>cyberforge init --operator</span>
            <span className="cf-cursor" />
          </div>
        </div>

        {/* Bottom: version */}
        <div style={{ marginTop: '2rem', fontSize: '0.55rem', color: 'var(--cf-text-ghost)', letterSpacing: '0.12em', fontFamily: 'IBM Plex Mono, monospace' }}>
          <span style={{ color: 'var(--cf-fire)', opacity: 0.35 }}>■</span>
          {'  '}v0.1.0-mvp{'  '}·{'  '}phase 1{'  '}·{'  '}cyberforge.io
        </div>
      </div>

      {/* ── Form Panel ───────────────────────────────────── */}
      <div
        style={{
          flex: 1,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '3rem',
          position: 'relative',
          zIndex: 1,
        }}
      >
        <div
          className="cf-rise"
          style={{ width: '100%', maxWidth: 360, animationDelay: '0.1s' }}
        >
          <div className="cf-tag" style={{ marginBottom: '0.8rem' }}>[ operator registration ]</div>

          <div className="cf-display" style={{ fontSize: '2.4rem', marginBottom: '0.35rem' }}>
            INITIALIZE
          </div>
          <p style={{ fontSize: '0.6rem', color: 'var(--cf-text-dim)', letterSpacing: '0.18em', textTransform: 'uppercase', marginBottom: '2.75rem', fontFamily: 'IBM Plex Mono, monospace' }}>
            create your operator account
          </p>

          <form onSubmit={handleSubmit}>
            <div className="cf-field">
              <label className="cf-field-label">Email Address</label>
              <input
                className="cf-input"
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="operator@cyberforge.io"
                required
                autoComplete="email"
              />
            </div>

            <div className="cf-field">
              <label className="cf-field-label">Password</label>
              <input
                className="cf-input"
                type="password"
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="min. 8 characters"
                required
                minLength={8}
              />
            </div>

            {error && (
              <div className="cf-error">
                <span className="cf-error-icon">!</span>
                {error}
              </div>
            )}

            <button
              type="submit"
              className="cf-btn cf-btn-fire"
              disabled={loading}
              style={{ width: '100%', padding: '1rem 1.5rem', marginTop: '0.25rem' }}
            >
              {loading ? '> INITIALIZING...' : '> CREATE ACCOUNT'}
            </button>
          </form>

          <div
            style={{
              marginTop: '2.25rem',
              paddingTop: '1.5rem',
              borderTop: '1px solid var(--cf-border)',
              fontSize: '0.62rem',
              color: 'var(--cf-text-dim)',
              letterSpacing: '0.1em',
              textTransform: 'uppercase',
              fontFamily: 'IBM Plex Mono, monospace',
            }}
          >
            Already an operator?{' '}
            <Link
              to="/login"
              style={{ color: 'var(--cf-fire)', textDecoration: 'none', transition: 'opacity 0.15s' }}
              onMouseEnter={e => (e.currentTarget.style.opacity = '0.75')}
              onMouseLeave={e => (e.currentTarget.style.opacity = '1')}
            >
              AUTHENTICATE →
            </Link>
          </div>
        </div>
      </div>
    </div>
  )
}
