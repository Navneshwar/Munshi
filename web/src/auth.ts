import { createClient, type SupabaseClient } from '@supabase/supabase-js'

// Supabase Auth in the browser: email code or Google. The API checks the access token on every call.
let client: SupabaseClient | null = null

export const authEnabled = () => client !== null

/** True when the server wants a login. Throws when the server cannot be reached. */
export async function initAuth(): Promise<boolean> {
  if (client) return true
  const response = await fetch('/api/auth/config')
  const config = await response.json() as { enabled?: boolean; supabase_url?: string; supabase_anon_key?: string }
  if (!config.enabled) return false
  if (!config.supabase_url || !config.supabase_anon_key) throw new Error('Login is turned on but not set up on the server.')
  client = createClient(config.supabase_url, config.supabase_anon_key)
  return true
}

export async function authHeader(): Promise<Record<string, string>> {
  if (!client) return {}
  const { data } = await client.auth.getSession()
  return data.session ? { Authorization: `Bearer ${data.session.access_token}` } : {}
}

export const hasSession = async () => Boolean((await client?.auth.getSession())?.data.session)
export const onSessionChange = (callback: (signedIn: boolean) => void) =>
  client!.auth.onAuthStateChange((_event, session) => callback(Boolean(session))).data.subscription.unsubscribe

export async function sendCode(email: string) {
  const { error } = await client!.auth.signInWithOtp({ email, options: { shouldCreateUser: true } })
  if (error) throw new Error(error.message)
}
export async function verifyCode(email: string, token: string) {
  const { error } = await client!.auth.verifyOtp({ email, token, type: 'email' })
  if (error) throw new Error(error.message)
}
export async function signInWithGoogle() {
  const { error } = await client!.auth.signInWithOAuth({ provider: 'google', options: { redirectTo: window.location.origin } })
  if (error) throw new Error(error.message)
}
export const signOut = async () => { await client?.auth.signOut() }
