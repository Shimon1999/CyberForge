import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { getReport, type Report, type ReportFinding, type MissedVuln } from '../api/report'
import { ApiError } from '../api/client'

const SEVERITY_COLOR: Record<string, string> = {
  CRITICAL: 'var(--cf-fire)',
  HIGH:     '#e05555',
  MEDIUM:   '#d4a017',
  LOW:      'var(--cf-text-dim)',
}

function SeverityBadge({ severity }: { severity: string | null }) {
  const color = severity ? (SEVERITY_COLOR[severity] ?? 'var(--cf-text-dim)') : 'var(--cf-text-dim)'
  return (
    <span style={{
      fontSize: '0.55rem', letterSpacing: '0.12em', padding: '0.2rem 0.5rem',
      border: `1px solid ${color}`, color, fontFamily: 'IBM Plex Mono, monospace',
    }}>
      {severity ?? 'UNKNOWN'}
    </span>
  )
}

function FindingCard({ finding, index }: { finding: ReportFinding; index: number }) {
  const [showDiff, setShowDiff] = useState(false)
  return (
    <div className="cf-rise" style={{
      background: 'var(--cf-surface)', border: '1px solid var(--cf-border)',
      borderTop: `2px solid ${finding.status === 'CONFIRMED' ? 'var(--cf-fire)' : '#d4a017'}`,
      padding: '1.25rem 1.5rem', marginBottom: '1rem',
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
        <span style={{ fontSize: '0.55rem', color: 'var(--cf-text-dim)', letterSpacing: '0.14em' }}>
          STEP {index + 1}
        </span>
        <span style={{ fontSize: '0.75rem', color: 'var(--cf-text)', fontWeight: 600 }}>
          {finding.vuln_type}
        </span>
        <SeverityBadge severity={finding.severity} />
        <span style={{
          fontSize: '0.55rem', color: finding.status === 'CONFIRMED' ? 'var(--cf-fire)' : '#d4a017',
          letterSpacing: '0.12em',
        }}>
          {finding.status}
        </span>
        <span style={{ fontSize: '0.55rem', color: 'var(--cf-text-dim)', marginLeft: 'auto' }}>
          {Math.round(finding.confidence * 100)}% confidence
        </span>
      </div>

      <div style={{ marginBottom: '0.75rem' }}>
        <div style={{ fontSize: '0.55rem', color: 'var(--cf-text-dim)', letterSpacing: '0.14em', marginBottom: '0.3rem' }}>
          EVIDENCE
        </div>
        <p style={{ fontSize: '0.72rem', color: 'var(--cf-text)', margin: 0, lineHeight: 1.6 }}>
          {finding.evidence}
        </p>
      </div>

      <div style={{ marginBottom: '0.75rem' }}>
        <div style={{ fontSize: '0.55rem', color: 'var(--cf-text-dim)', letterSpacing: '0.14em', marginBottom: '0.3rem' }}>
          REQUEST
        </div>
        <div style={{
          background: 'var(--cf-bg)', border: '1px solid var(--cf-border)',
          padding: '0.5rem 0.75rem', fontSize: '0.68rem', color: 'var(--cf-ice)',
          fontFamily: 'IBM Plex Mono, monospace',
        }}>
          {finding.request_log.method} {finding.request_log.url} → {finding.request_log.status_code}
        </div>
      </div>

      <div style={{ marginBottom: '0.75rem' }}>
        <div style={{ fontSize: '0.55rem', color: 'var(--cf-text-dim)', letterSpacing: '0.14em', marginBottom: '0.3rem' }}>
          VULNERABLE CODE — {finding.file_path}:{finding.line_number}
        </div>
        <pre style={{
          background: 'var(--cf-bg)', border: '1px solid var(--cf-border)',
          padding: '0.75rem', fontSize: '0.68rem', color: 'var(--cf-text)',
          margin: 0, overflowX: 'auto', fontFamily: 'IBM Plex Mono, monospace', lineHeight: 1.6,
        }}>
          {finding.code_snippet}
        </pre>
      </div>

      <div>
        <button
          style={{
            background: 'none', border: 'none', cursor: 'pointer',
            fontSize: '0.55rem', color: 'var(--cf-text-dim)', letterSpacing: '0.14em',
            padding: 0, marginBottom: '0.3rem', fontFamily: 'IBM Plex Mono, monospace',
          }}
          onClick={() => setShowDiff(v => !v)}
        >
          REMEDIATION {showDiff ? '▲' : '▼'}
        </button>
        {showDiff && (
          <pre style={{
            background: 'var(--cf-bg)', border: '1px solid var(--cf-border)',
            padding: '0.75rem', fontSize: '0.68rem', margin: 0,
            overflowX: 'auto', fontFamily: 'IBM Plex Mono, monospace', lineHeight: 1.6,
          }}>
            {finding.remediation_diff.split('\n').map((line, i) => (
              <div key={i} style={{
                color: line.startsWith('+') ? '#4ade80'
                     : line.startsWith('-') ? '#f87171'
                     : 'var(--cf-text-dim)',
              }}>
                {line}
              </div>
            ))}
          </pre>
        )}
      </div>
    </div>
  )
}

function MissedVulnRow({ vuln }: { vuln: MissedVuln }) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: '0.75rem',
      padding: '0.6rem 0', borderBottom: '1px solid var(--cf-border)',
      flexWrap: 'wrap',
    }}>
      <span style={{ fontSize: '0.7rem', color: 'var(--cf-text)', minWidth: 140 }}>
        {vuln.vuln_type}
      </span>
      <span style={{ fontSize: '0.58rem', color: 'var(--cf-text-dim)' }}>
        {vuln.owasp_id ?? ''}
      </span>
      <SeverityBadge severity={vuln.severity} />
      <span style={{ fontSize: '0.65rem', color: 'var(--cf-text-dim)', flex: 1 }}>
        {vuln.description}
      </span>
    </div>
  )
}

export function ReportPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [report, setReport] = useState<Report | null>(null)
  const [notReady, setNotReady] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!id) return
    getReport(id)
      .then(setReport)
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 404) {
          setNotReady(true)
        } else {
          setError('Failed to load report.')
        }
      })
  }, [id])

  return (
    <div className="cf-grid" style={{ minHeight: '100vh' }}>
      <nav className="cf-nav cf-fade">
        <div className="cf-display" style={{ fontSize: '1.3rem' }}>
          CYBER<span style={{ color: 'var(--cf-fire)' }}>FORGE</span>
        </div>
        <button
          className="cf-btn cf-btn-ghost"
          onClick={() => navigate('/dashboard')}
          style={{ padding: '0.4rem 0.9rem', fontSize: '0.6rem' }}
        >
          ← DASHBOARD
        </button>
      </nav>

      <main style={{ maxWidth: 860, margin: '0 auto', padding: '3rem 2.5rem' }}>
        <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// exploit report</div>

        {notReady && (
          <div style={{ color: 'var(--cf-text-dim)', fontSize: '0.75rem', marginTop: '2rem' }}>
            Report not yet generated. The attack may still be running.
          </div>
        )}

        {error && (
          <div className="cf-error">
            <span className="cf-error-icon">!</span>{error}
          </div>
        )}

        {report && (
          <>
            {/* Coverage summary */}
            <div style={{
              background: 'var(--cf-surface)', border: '1px solid var(--cf-border)',
              borderTop: '2px solid var(--cf-fire)', padding: '1.5rem 2rem',
              marginBottom: '2.5rem', display: 'flex', alignItems: 'center', gap: '2rem',
            }}>
              <div>
                <div style={{ fontSize: '3rem', fontWeight: 700, color: 'var(--cf-fire)', lineHeight: 1 }}>
                  {report.coverage_pct.toFixed(1)}%
                </div>
                <div style={{ fontSize: '0.65rem', color: 'var(--cf-text-dim)', marginTop: '0.3rem', letterSpacing: '0.1em' }}>
                  COVERAGE
                </div>
              </div>
              <div style={{ borderLeft: '1px solid var(--cf-border)', paddingLeft: '2rem' }}>
                <div style={{ fontSize: '0.8rem', color: 'var(--cf-text)', marginBottom: '0.25rem' }}>
                  {report.findings.filter(f => f.status === 'CONFIRMED').length} confirmed
                  {report.findings.filter(f => f.status === 'PARTIAL').length > 0 && (
                    <span style={{ color: '#d4a017', marginLeft: '0.5rem' }}>
                      + {report.findings.filter(f => f.status === 'PARTIAL').length} partial
                    </span>
                  )}
                </div>
                <div style={{ fontSize: '0.65rem', color: 'var(--cf-text-dim)' }}>
                  {report.missed_vulns.length} missed · {report.findings.length + report.missed_vulns.length} total injected
                </div>
              </div>
            </div>

            {/* Kill chain */}
            {report.kill_chain.length > 0 && (
              <div style={{ marginBottom: '2.5rem' }}>
                <div className="cf-tag" style={{ marginBottom: '1rem' }}>// kill chain</div>
                {report.kill_chain.map((finding, i) => (
                  <FindingCard key={`${finding.vuln_type}-${i}`} finding={finding} index={i} />
                ))}
              </div>
            )}

            {/* Partial findings (not in kill chain) */}
            {report.findings.filter(f => f.status === 'PARTIAL').length > 0 && (
              <div style={{ marginBottom: '2.5rem' }}>
                <div className="cf-tag" style={{ marginBottom: '1rem' }}>// partial findings</div>
                {report.findings
                  .filter(f => f.status === 'PARTIAL')
                  .map((finding, i) => (
                    <FindingCard key={`partial-${finding.vuln_type}-${i}`} finding={finding} index={i} />
                  ))}
              </div>
            )}

            {/* Missed vulnerabilities */}
            {report.missed_vulns.length > 0 && (
              <div>
                <div className="cf-tag" style={{ marginBottom: '1rem' }}>
                  // missed ({report.missed_vulns.length})
                </div>
                <div style={{
                  background: 'var(--cf-surface)', border: '1px solid var(--cf-border)',
                  padding: '0.5rem 1rem',
                }}>
                  {report.missed_vulns.map((v, i) => (
                    <MissedVulnRow key={i} vuln={v} />
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  )
}
