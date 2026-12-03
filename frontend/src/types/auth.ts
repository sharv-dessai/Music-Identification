export interface AuthUser {
  id: string
  email: string
  name: string
  picture?: string | null
  provider: 'google' | 'email' | string
}

export interface AuthResponse {
  access_token: string
  token_type: string
  user: AuthUser
}

export interface AuthConfigResponse {
  google_client_id: string
  google_enabled: boolean
}
