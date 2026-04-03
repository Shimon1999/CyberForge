import type { Environment } from '../api/environments'

const STATUS_COLORS: Record<string, string> = {
  GENERATING: 'var(--cf-text-dim)',
  BUILDING:   'var(--cf-text-dim)',
  STARTING:   'var(--cf-text-dim)',
  READY:      'var(--cf-ice)',
  ATTACKING:  'var(--cf-fire)',
  COMPLETED:  'var(--cf-ice)',
  EXPIRED:    'var(--cf-text-ghost)',
  ERROR:      '#ff3a4a',
}

interface Props {
  env: Environment
  onClick?: () => void
}

export function EnvironmentCard({ env, onClick }: Props) {
  const color = STATUS_COLORS[env.status] ?? 'var(--cf-text-dim)'

  return (
    <div
      onClick={onClick}
      style={{
        background: 'var(--cf-surface)',
        border: '1px solid var(--cf-border)',
        padding: '1.25rem 1.5rem',
        cursor: onClick ? 'pointer' : 'default',
        position: 'relative',
        overflow: 'hidden',
        transition: 'border-color 0.15s',
      }}
      onMouseEnter={e => { if (onClick) (e.currentTarget as HTMLDivElement).style.borderColor = 'rgba(255,255,255,0.12)' }}
      onMouseLeave={e => { if (onClick) (e.currentTarget as HTMLDivElement).style.borderColor = 'var(--cf-border)' }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.75rem' }}>
        <span style={{ fontFamily: 'IBM Plex Mono, monospace', fontSize: '0.62rem', letterSpacing: '0.12em', color: 'var(--cf-text-dim)', textTransform: 'uppercase' }}>
          {env.app_type}
        </span>
        <span style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
          <span style={{ width: 6, height: 6, borderRadius: '50%', background: color, boxShadow: `0 0 6px ${color}` }} />
          <span style={{ fontFamily: 'IBM Plex Mono, monospace', fontSize: '0.55rem', letterSpacing: '0.14em', color, textTransform: 'uppercase' }}>
            {env.status}
          </span>
        </span>
      </div>

      <div style={{ fontSize: '0.62rem', color: 'var(--cf-text-ghost)', fontFamily: 'IBM Plex Mono, monospace', letterSpacing: '0.06em', marginBottom: '0.5rem' }}>
        {env.vuln_types.join(' · ')}
      </div>

      {env.target_url && (
        <div style={{ fontSize: '0.6rem', color: 'var(--cf-fire)', fontFamily: 'IBM Plex Mono, monospace', opacity: 0.8 }}>
          {env.target_url}
        </div>
      )}
    </div>
  )
}
