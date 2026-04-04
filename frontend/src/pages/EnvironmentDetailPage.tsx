import { useEffect, useState, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { environmentsApi, type Environment } from '../api/environments'
import { startAttack } from '../api/agent'

const STATUS_STEPS = ['GENERATING', 'BUILDING', 'STARTING', 'READY']

const LOG_LINES: Record<string, string> = {
  GENERATING: '> Selecting template and calling LLM...',
  BUILDING:   '> Building Docker image...',
  STARTING:   '> Starting containers and health check...',
  READY:      '> Environment is live.',
  ERROR:      '> Generation failed.',
}

export function EnvironmentDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [env, setEnv] = useState<Environment | null>(null)
  const [logs, setLogs] = useState<string[]>(['> Initializing...'])
  const [error, setError] = useState('')
  const seenStatuses = useRef(new Set<string>())
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(() => {
    if (!id) return

    const poll = async () => {
      try {
        const data = await environmentsApi.get(id)
        setEnv(data)

        if (!seenStatuses.current.has(data.status)) {
          seenStatuses.current.add(data.status)
          const line = LOG_LINES[data.status] ?? `> Status: ${data.status}`
          setLogs(prev => [...prev, line])
        }

        if (['READY', 'COMPLETED', 'ERROR', 'EXPIRED'].includes(data.status)) {
          if (pollRef.current) clearInterval(pollRef.current)
        }
      } catch {
        setError('Failed to load environment.')
        if (pollRef.current) clearInterval(pollRef.current)
      }
    }

    poll()
    pollRef.current = setInterval(poll, 2000)
    return () => { if (pollRef.current) clearInterval(pollRef.current) }
  }, [id])

  const statusIndex = STATUS_STEPS.indexOf(env?.status ?? '')

  return (
    <div className="cf-grid" style={{ minHeight: '100vh', position: 'relative' }}>
      <nav className="cf-nav cf-fade">
        <div className="cf-display" style={{ fontSize: '1.3rem' }}>
          CYBER<span style={{ color: 'var(--cf-fire)' }}>FORGE</span>
        </div>
        <button className="cf-btn cf-btn-ghost" onClick={() => navigate('/dashboard')} style={{ padding: '0.4rem 0.9rem', fontSize: '0.6rem' }}>
          ← DASHBOARD
        </button>
      </nav>

      <main style={{ maxWidth: 800, margin: '0 auto', padding: '3rem 2.5rem' }}>
        <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// environment status</div>
        <div className="cf-heading" style={{ fontSize: '1.8rem', marginBottom: '2rem' }}>
          {env?.app_type?.toUpperCase() ?? 'LOADING'} ENVIRONMENT
        </div>

        <div style={{ display: 'flex', gap: '1px', background: 'var(--cf-border)', marginBottom: '2rem' }}>
          {STATUS_STEPS.map((s, i) => (
            <div key={s} style={{
              flex: 1,
              background: i <= statusIndex ? 'var(--cf-fire)' : 'var(--cf-surface)',
              height: 4,
              transition: 'background 0.4s',
            }} />
          ))}
        </div>

        <div className="cf-terminal" style={{ marginBottom: '2rem', minHeight: 140 }}>
          {logs.map((line, i) => (
            <div className="cf-terminal-row" key={i} style={{ color: i === logs.length - 1 ? 'var(--cf-text-dim)' : 'var(--cf-text-ghost)' }}>
              {line}{i === logs.length - 1 && env?.status !== 'READY' && env?.status !== 'ERROR' && <span className="cf-cursor" />}
            </div>
          ))}
        </div>

        {env?.status === 'READY' && (
          <div className="cf-rise" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ background: 'var(--cf-surface)', border: '1px solid var(--cf-border)', borderTop: '1px solid var(--cf-ice)', padding: '1.25rem 1.5rem' }}>
              <div style={{ fontSize: '0.58rem', color: 'var(--cf-text-dim)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.14em', marginBottom: '0.4rem' }}>TARGET URL</div>
              <div style={{ fontSize: '0.85rem', color: 'var(--cf-ice)', fontFamily: 'IBM Plex Mono, monospace' }}>{env.target_url ?? 'Pending...'}</div>
            </div>
            <div style={{ display: 'flex', gap: '1rem' }}>
              <button
                className="cf-btn cf-btn-fire"
                style={{ padding: '0.85rem 2rem', flex: 1 }}
                onClick={() => startAttack(env.id).then(() => navigate(`/environments/${env.id}/attack`))}
              >
                LAUNCH ATTACK →
              </button>
              {env.postman_collection && (
                <button
                  className="cf-btn cf-btn-ghost"
                  style={{ padding: '0.85rem 1.5rem' }}
                  onClick={() => {
                    const blob = new Blob([JSON.stringify(env.postman_collection, null, 2)], { type: 'application/json' })
                    const url = URL.createObjectURL(blob)
                    const a = document.createElement('a')
                    a.href = url; a.download = 'collection.json'; a.click()
                    URL.revokeObjectURL(url)
                  }}
                >
                  POSTMAN ↓
                </button>
              )}
            </div>
          </div>
        )}

        {env?.status === 'ERROR' && (
          <div className="cf-error">
            <span className="cf-error-icon">!</span>
            {env.error_message ?? 'Generation failed. Please try again.'}
          </div>
        )}

        {error && (
          <div className="cf-error">
            <span className="cf-error-icon">!</span>{error}
          </div>
        )}
      </main>
    </div>
  )
}
