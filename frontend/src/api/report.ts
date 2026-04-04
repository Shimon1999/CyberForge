import client from './client'

export interface ReportFinding {
  vuln_type: string
  owasp_id: string | null
  name: string | null
  severity: string | null
  confidence: number
  status: 'CONFIRMED' | 'PARTIAL'
  evidence: string
  request_log: {
    method: string
    url: string
    request_body: unknown
    status_code: number
    response_body: string
  }
  code_snippet: string
  file_path: string
  line_number: number
  remediation_diff: string
}

export interface MissedVuln {
  vuln_type: string
  owasp_id: string | null
  name: string | null
  severity: string | null
  description: string
  endpoint: string | null
  method: string | null
}

export interface Report {
  id: string
  env_id: string
  run_id: string
  coverage_pct: number
  kill_chain: ReportFinding[]
  findings: ReportFinding[]
  missed_vulns: MissedVuln[]
  generated_at: string
}

export const getReport = (envId: string): Promise<Report> =>
  client.get<Report>(`/environments/${envId}/report`)
