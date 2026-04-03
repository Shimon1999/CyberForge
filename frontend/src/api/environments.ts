import client from './client'

export type AppType = 'fintech' | 'healthcare' | 'ecommerce'
export type VulnType =
  | 'BOLA' | 'BROKEN_AUTH' | 'MASS_ASSIGNMENT' | 'NO_PAGINATION'
  | 'BROKEN_FUNC_AUTH' | 'ABUSE_FLOW' | 'SSRF'
  | 'SECURITY_MISCONFIG' | 'INVENTORY' | 'UNSAFE_API'

export interface Environment {
  id: string
  org_id: string
  created_by: string
  app_type: AppType
  status: string
  vuln_types: VulnType[]
  target_url: string | null
  ttl_minutes: number
  ttl_expires_at: string | null
  postman_collection: Record<string, unknown> | null
  error_message: string | null
  created_at: string
}

export interface CreateEnvironmentPayload {
  app_type: AppType
  vuln_types: VulnType[]
  ttl_minutes: 30 | 60 | 120 | 240
  org_id: string
}

export const environmentsApi = {
  create: (payload: CreateEnvironmentPayload) =>
    client.post<Environment>('/environments', payload),

  get: (id: string) =>
    client.get<Environment>(`/environments/${id}`),

  list: (orgId: string, status?: string) => {
    const params = new URLSearchParams({ org_id: orgId })
    if (status) params.set('status', status)
    return client.get<{ items: Environment[]; total: number }>(`/environments?${params}`)
  },
}
