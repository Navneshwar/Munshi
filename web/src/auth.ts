import { createClient, type SupabaseClient } from '@supabase/supabase-js'

// Supabase Auth in the browser: emailed sign-in link or Google. The API checks the access token on every call.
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
// Supabase calls this once straight away with INITIAL_SESSION; callers must ignore that event.
export function onSessionChange(callback: (event: string, signedIn: boolean) => void) {
  const { data } = client!.auth.onAuthStateChange((event, session) => callback(event, Boolean(session)))
  return () => data.subscription.unsubscribe()
}

export async function sendLink(email: string) {
  const { error } = await client!.auth.signInWithOtp({ email, options: { shouldCreateUser: true, emailRedirectTo: window.location.origin } })
  if (error) throw new Error(error.message)
}
export async function signInWithGoogle() {
  const { error } = await client!.auth.signInWithOAuth({ provider: 'google', options: { redirectTo: window.location.origin } })
  if (error) throw new Error(error.message)
}
export const signOut = async () => { await client?.auth.signOut() }

export async function signInPassword(email: string, password: string) {
  const { error } = await client!.auth.signInWithPassword({ email, password })
  if (error) throw new Error(error.message)
}
export async function signUpPassword(email: string, password: string) {
  const { error } = await client!.auth.signUp({ email, password, options: { emailRedirectTo: window.location.origin } })
  if (error) throw new Error(error.message)
}
export async function resendConfirmation(email: string) {
  const { error } = await client!.auth.resend({ type: 'signup', email, options: { emailRedirectTo: window.location.origin } })
  if (error) throw new Error(error.message)
}
export async function sendReset(email: string) {
  const { error } = await client!.auth.resetPasswordForEmail(email, { redirectTo: window.location.origin })
  if (error) throw new Error(error.message)
}
export async function updatePassword(password: string) {
  const { error } = await client!.auth.updateUser({ password })
  if (error) throw new Error(error.message)
}
