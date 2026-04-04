import client from './client'

export interface AgentRun {
  id: string
  env_id: string
  status: string
  hints: string[]
  started_at: string | null
  completed_at: string | null
  created_at: string
}

export interface AgentFinding {
  id: string
  run_id: string
  env_id: string
  vuln_type: string
  confidence: number
  evidence: string
  request_log: Record<string, unknown>
  discovered_at: string
}

export interface AttackStatus {
  run: AgentRun
  findings: AgentFinding[]
}

export const startAttack = (envId: string, hints: string[] = []): Promise<AgentRun> =>
  client.post(`/environments/${envId}/attack`, { hints })

export const getAttackStatus = (envId: string): Promise<AttackStatus> =>
  client.get(`/environments/${envId}/attack`)

export const addHint = (envId: string, hint: string): Promise<AgentRun> =>
  client.post(`/environments/${envId}/attack/hints`, { hint })

export const stopAttack = (envId: string): Promise<void> =>
  client.delete(`/environments/${envId}/attack`)
