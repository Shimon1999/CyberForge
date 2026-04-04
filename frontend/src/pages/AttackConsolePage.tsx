import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { addHint, stopAttack } from '../api/agent'
import { useAttackStream } from '../hooks/useAttackStream'

export default function AttackConsolePage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { steps, status, findingsCount } = useAttackStream(id!)
  const [hint, setHint] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const handleHint = async () => {
    if (!hint.trim() || !id) return
    setSubmitting(true)
    try {
      await addHint(id, hint.trim())
      setHint('')
    } finally {
      setSubmitting(false)
    }
  }

  const handleStop = async () => {
    if (!id) return
    await stopAttack(id)
    navigate(`/environments/${id}`)
  }

  // Auto-navigate to report when complete (report page built in Phase 5)
  // useEffect(() => { if (status === 'complete') navigate(`/environments/${id}/report`) }, [status])

  return (
    <div className="cf-page">
      <div className="cf-attack-header">
        <div className="cf-attack-title">
          <span className="cf-label">ATTACK CONSOLE</span>
          <span className={`cf-badge cf-badge--${status}`}>
            {status === 'running' && <span className="cf-pulse" />}
            {status.toUpperCase()}
          </span>
        </div>
        <div className="cf-attack-controls">
          <input
            className="cf-input"
            placeholder="Add hint for agent..."
            value={hint}
            onChange={e => setHint(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && handleHint()}
          />
          <button className="cf-btn cf-btn--secondary" onClick={handleHint} disabled={submitting}>
            → HINT
          </button>
          <button className="cf-btn cf-btn--danger" onClick={handleStop}>
            STOP
          </button>
        </div>
      </div>

      {status === 'complete' && (
        <div className="cf-complete-banner" style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <span>Attack complete — {findingsCount} finding{findingsCount !== 1 ? 's' : ''} confirmed.</span>
          <button
            className="cf-btn cf-btn-fire"
            style={{ padding: '0.5rem 1.25rem', fontSize: '0.6rem' }}
            onClick={() => navigate(`/environments/${id}/report`)}
          >
            VIEW REPORT →
          </button>
        </div>
      )}

      <div className="cf-steps">
        {steps.length === 0 && status === 'connecting' && (
          <div className="cf-step-empty">Connecting to agent stream...</div>
        )}
        {steps.length === 0 && status === 'running' && (
          <div className="cf-step-empty">Agent starting — first step arriving soon...</div>
        )}
        {steps.map(step => (
          <div key={step.step_number} className="cf-step-card">
            <div className="cf-step-number">STEP {step.step_number}</div>
            <div className="cf-step-section cf-step-thought">
              <span className="cf-step-label">THOUGHT</span>
              <p>{step.thought}</p>
            </div>
            <div className="cf-step-section cf-step-action">
              <span className="cf-step-label">ACTION</span>
              <p>{step.action}</p>
            </div>
            <div className="cf-step-section cf-step-observation">
              <span className="cf-step-label">OBSERVATION</span>
              <p>{step.observation}</p>
              {step.finding && (
                <span className="cf-finding-badge">
                  ✓ {step.finding.vuln_type} ({Math.round(step.finding.confidence * 100)}%)
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
