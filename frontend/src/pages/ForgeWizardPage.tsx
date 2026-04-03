import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { environmentsApi, type AppType, type VulnType } from '../api/environments'

const APP_TYPES: { id: AppType; label: string; desc: string }[] = [
  { id: 'fintech',    label: 'FINTECH',    desc: 'Banking API — accounts, transactions, wire transfers' },
  { id: 'healthcare', label: 'HEALTHCARE', desc: 'Patient records, prescriptions, lab results' },
  { id: 'ecommerce',  label: 'E-COMMERCE', desc: 'Products, orders, discount coupons' },
]

const VULNS: { id: VulnType; label: string; desc: string }[] = [
  { id: 'BOLA',               label: 'API1 — BOLA',               desc: 'No ownership check on resource endpoints' },
  { id: 'BROKEN_AUTH',        label: 'API2 — Broken Auth',        desc: 'No rate limit, weak JWT secret, no expiry' },
  { id: 'MASS_ASSIGNMENT',    label: 'API3 — Mass Assignment',    desc: 'Unfiltered object update + sensitive field leak' },
  { id: 'NO_PAGINATION',      label: 'API4 — Resource Consumption', desc: 'No pagination on expensive list endpoints' },
  { id: 'BROKEN_FUNC_AUTH',   label: 'API5 — Broken Func Auth',   desc: 'Admin routes accessible by regular users' },
  { id: 'ABUSE_FLOW',         label: 'API6 — Abuse Flow',         desc: 'Unlimited coupon redemption, no abuse detection' },
  { id: 'SSRF',               label: 'API7 — SSRF',               desc: 'User URL passed directly to internal HTTP fetch' },
  { id: 'SECURITY_MISCONFIG', label: 'API8 — Security Misconfig', desc: 'Debug on, open CORS, hardcoded secrets' },
  { id: 'INVENTORY',          label: 'API9 — Inventory',          desc: '/v1/ still active alongside /v2/ with no auth' },
  { id: 'UNSAFE_API',         label: 'API10 — Unsafe API',        desc: 'Third-party data used in raw SQL query' },
]

const TTL_OPTIONS = [
  { value: 30,  label: '30 MIN' },
  { value: 60,  label: '1 HOUR' },
  { value: 120, label: '2 HOURS' },
  { value: 240, label: '4 HOURS' },
]

export function ForgeWizardPage() {
  const { user } = useAuth()
  const navigate = useNavigate()

  const [step, setStep] = useState(1)
  const [appType, setAppType] = useState<AppType | null>(null)
  const [selectedVulns, setSelectedVulns] = useState<Set<VulnType>>(new Set())
  const [ttl, setTtl] = useState<30 | 60 | 120 | 240>(60)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const toggleVuln = (v: VulnType) => {
    setSelectedVulns(prev => {
      const next = new Set(prev)
      next.has(v) ? next.delete(v) : next.add(v)
      return next
    })
  }

  const selectAll = () => setSelectedVulns(new Set(VULNS.map(v => v.id)))
  const clearAll  = () => setSelectedVulns(new Set())

  const handleForge = async () => {
    if (!appType || selectedVulns.size === 0) return
    setLoading(true)
    setError('')
    try {
      const env = await environmentsApi.create({
        app_type: appType,
        vuln_types: [...selectedVulns],
        ttl_minutes: ttl,
        org_id: (user as unknown as Record<string, unknown>)?.org_id as string ?? '',
      })
      navigate(`/environments/${env.id}`)
    } catch {
      setError('Failed to start generation. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="cf-grid" style={{ minHeight: '100vh', position: 'relative' }}>
      <div className="cf-glow" style={{ width: 500, height: 400, background: 'var(--cf-fire)', top: '-15%', right: '-10%', opacity: 0.1, animationDuration: '14s' }} />

      <nav className="cf-nav cf-fade">
        <div className="cf-display" style={{ fontSize: '1.3rem', letterSpacing: '0.01em' }}>
          CYBER<span style={{ color: 'var(--cf-fire)' }}>FORGE</span>
        </div>
        <div style={{ display: 'flex', gap: '2rem' }}>
          {[1,2,3,4].map(s => (
            <div key={s} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <div style={{
                width: 20, height: 20,
                borderRadius: '50%',
                background: step >= s ? 'var(--cf-fire)' : 'transparent',
                border: `1px solid ${step >= s ? 'var(--cf-fire)' : 'var(--cf-border)'}`,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: '0.55rem', color: step >= s ? '#fff' : 'var(--cf-text-dim)',
                fontFamily: 'IBM Plex Mono, monospace',
              }}>{s}</div>
              <span style={{ fontSize: '0.55rem', color: step >= s ? 'var(--cf-text)' : 'var(--cf-text-dim)', letterSpacing: '0.14em', fontFamily: 'IBM Plex Mono, monospace', textTransform: 'uppercase' }}>
                {['APP TYPE','VULNS','TTL','FORGE'][s-1]}
              </span>
            </div>
          ))}
        </div>
      </nav>

      <main style={{ maxWidth: 900, margin: '0 auto', padding: '3rem 2.5rem' }}>

        {step === 1 && (
          <div className="cf-rise">
            <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// step 1 of 4</div>
            <div className="cf-heading" style={{ fontSize: '1.8rem', marginBottom: '2rem' }}>SELECT APP TYPE</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '1px', background: 'var(--cf-border)', marginBottom: '2rem' }}>
              {APP_TYPES.map(at => (
                <div
                  key={at.id}
                  onClick={() => setAppType(at.id)}
                  style={{
                    background: appType === at.id ? 'var(--cf-elevated)' : 'var(--cf-surface)',
                    padding: '2rem 1.5rem',
                    cursor: 'pointer',
                    borderTop: appType === at.id ? '2px solid var(--cf-fire)' : '2px solid transparent',
                    transition: 'all 0.15s',
                  }}
                >
                  <div className="cf-heading" style={{ fontSize: '1.1rem', marginBottom: '0.5rem', color: appType === at.id ? 'var(--cf-fire)' : 'var(--cf-text)' }}>{at.label}</div>
                  <div style={{ fontSize: '0.65rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', lineHeight: 1.7 }}>{at.desc}</div>
                </div>
              ))}
            </div>
            <button className="cf-btn cf-btn-fire" disabled={!appType} onClick={() => setStep(2)} style={{ padding: '0.85rem 2rem' }}>
              NEXT →
            </button>
          </div>
        )}

        {step === 2 && (
          <div className="cf-rise">
            <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// step 2 of 4</div>
            <div className="cf-heading" style={{ fontSize: '1.8rem', marginBottom: '0.5rem' }}>SELECT VULNERABILITIES</div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '1.5rem', marginBottom: '1.5rem' }}>
              <span style={{ fontSize: '0.62rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace' }}>{selectedVulns.size} / 10 selected</span>
              <button onClick={selectAll} style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: '0.6rem', color: 'var(--cf-fire)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.1em' }}>SELECT ALL</button>
              <button onClick={clearAll}  style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: '0.6rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.1em' }}>CLEAR</button>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1px', background: 'var(--cf-border)', marginBottom: '2rem' }}>
              {VULNS.map(v => {
                const selected = selectedVulns.has(v.id)
                return (
                  <div
                    key={v.id}
                    onClick={() => toggleVuln(v.id)}
                    style={{
                      background: selected ? 'var(--cf-elevated)' : 'var(--cf-surface)',
                      padding: '0.85rem 1.25rem',
                      cursor: 'pointer',
                      display: 'flex', alignItems: 'center', gap: '1rem',
                      borderLeft: `2px solid ${selected ? 'var(--cf-fire)' : 'transparent'}`,
                      transition: 'all 0.1s',
                    }}
                  >
                    <div style={{ width: 14, height: 14, border: `1px solid ${selected ? 'var(--cf-fire)' : 'var(--cf-border)'}`, background: selected ? 'var(--cf-fire)' : 'transparent', flexShrink: 0 }} />
                    <div>
                      <div style={{ fontSize: '0.65rem', fontFamily: 'IBM Plex Mono, monospace', color: selected ? 'var(--cf-text)' : 'var(--cf-text-dim)', letterSpacing: '0.1em' }}>{v.label}</div>
                      <div style={{ fontSize: '0.58rem', color: 'var(--cf-text-ghost)', fontFamily: 'IBM Plex Mono, monospace', marginTop: '0.15rem' }}>{v.desc}</div>
                    </div>
                  </div>
                )
              })}
            </div>
            <div style={{ display: 'flex', gap: '1rem' }}>
              <button className="cf-btn cf-btn-ghost" onClick={() => setStep(1)} style={{ padding: '0.75rem 1.5rem' }}>← BACK</button>
              <button className="cf-btn cf-btn-fire" disabled={selectedVulns.size === 0} onClick={() => setStep(3)} style={{ padding: '0.75rem 1.5rem' }}>NEXT →</button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="cf-rise">
            <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// step 3 of 4</div>
            <div className="cf-heading" style={{ fontSize: '1.8rem', marginBottom: '2rem' }}>SET ENVIRONMENT TTL</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '1px', background: 'var(--cf-border)', marginBottom: '2rem' }}>
              {TTL_OPTIONS.map(t => (
                <div
                  key={t.value}
                  onClick={() => setTtl(t.value as 30 | 60 | 120 | 240)}
                  style={{
                    background: ttl === t.value ? 'var(--cf-elevated)' : 'var(--cf-surface)',
                    padding: '2rem 1rem',
                    cursor: 'pointer',
                    textAlign: 'center',
                    borderTop: ttl === t.value ? '2px solid var(--cf-fire)' : '2px solid transparent',
                    transition: 'all 0.15s',
                  }}
                >
                  <div className="cf-heading" style={{ fontSize: '1.4rem', color: ttl === t.value ? 'var(--cf-fire)' : 'var(--cf-text)' }}>{t.label}</div>
                  <div style={{ fontSize: '0.55rem', color: 'var(--cf-text-ghost)', fontFamily: 'IBM Plex Mono, monospace', marginTop: '0.3rem', letterSpacing: '0.1em' }}>auto teardown</div>
                </div>
              ))}
            </div>
            <div style={{ display: 'flex', gap: '1rem' }}>
              <button className="cf-btn cf-btn-ghost" onClick={() => setStep(2)} style={{ padding: '0.75rem 1.5rem' }}>← BACK</button>
              <button className="cf-btn cf-btn-fire" onClick={() => setStep(4)} style={{ padding: '0.75rem 1.5rem' }}>NEXT →</button>
            </div>
          </div>
        )}

        {step === 4 && (
          <div className="cf-rise">
            <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// step 4 of 4</div>
            <div className="cf-heading" style={{ fontSize: '1.8rem', marginBottom: '2rem' }}>CONFIRM & FORGE</div>
            <div style={{ background: 'var(--cf-surface)', border: '1px solid var(--cf-border)', padding: '1.5rem', marginBottom: '2rem' }}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--cf-border)', paddingBottom: '0.75rem' }}>
                  <span style={{ fontSize: '0.6rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.14em', textTransform: 'uppercase' }}>App Type</span>
                  <span style={{ fontSize: '0.65rem', color: 'var(--cf-fire)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.1em' }}>{appType?.toUpperCase()}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--cf-border)', paddingBottom: '0.75rem' }}>
                  <span style={{ fontSize: '0.6rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.14em', textTransform: 'uppercase' }}>Vulnerabilities</span>
                  <span style={{ fontSize: '0.62rem', color: 'var(--cf-text)', fontFamily: 'IBM Plex Mono, monospace' }}>{selectedVulns.size} selected</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ fontSize: '0.6rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.14em', textTransform: 'uppercase' }}>TTL</span>
                  <span style={{ fontSize: '0.65rem', color: 'var(--cf-ice)', fontFamily: 'IBM Plex Mono, monospace' }}>{ttl} MIN</span>
                </div>
              </div>
            </div>
            {error && (
              <div className="cf-error" style={{ marginBottom: '1rem' }}>
                <span className="cf-error-icon">!</span>{error}
              </div>
            )}
            <div style={{ display: 'flex', gap: '1rem' }}>
              <button className="cf-btn cf-btn-ghost" onClick={() => setStep(3)} style={{ padding: '0.85rem 1.5rem' }}>← BACK</button>
              <button className="cf-btn cf-btn-fire" disabled={loading} onClick={handleForge} style={{ padding: '0.85rem 2rem', flex: 1 }}>
                {loading ? '> FORGING...' : '+ FORGE ENVIRONMENT'}
              </button>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
