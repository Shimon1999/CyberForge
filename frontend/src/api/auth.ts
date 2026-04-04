import client from './client'

export interface User { id: string; email: string; org_id: string | null; created_at: string }
export interface TokenResponse { access_token: string; refresh_token: string; token_type: string }

export const authApi = {
  register: (email: string, password: string) =>
    client.post<User>('/auth/register', { email, password }),

  login: (email: string, password: string) =>
    client.post<TokenResponse>('/auth/login', { email, password }),

  me: () => client.get<User>('/auth/me'),
}
