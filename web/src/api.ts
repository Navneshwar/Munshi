export type Reply = {
  reply_ta: string
  reply_en: string
  intent?: string
  heard?: string // the guess Munshi used, when Chrome gave several
  proposal?: { id: number; item_id: number; item_label: string; qty: number; unit: string; from: string; to: string }
  candidates?: { item_id: number; label: string }[]
  saved_request_id?: number
  wa_link?: string
  order_text?: string
  ok?: boolean
  balances?: { showcase: number; godown: number; total: number }
}
export type RequestItem = { id: number; customer: string | null; customer_phone: string | null; item_id: number | null; item: string; size: string | null; count: number; value_inr: number | null; status: 'waiting' | 'arrived' | 'called' | 'undone'; created_at: string; arrived_at: string | null; called_at: string | null }
export type StockItem = { id: number; name: string; size: string | null; label: string; unit: string; price_inr: number | null; reorder_level: number; supplier: string | null; showcase: number; godown: number; total: number; low: boolean }
export type Briefing = Reply & { low_stock: StockItem[]; turned_away: RequestItem[]; turned_away_value_inr: number; turned_away_unknown_count: number; callbacks: (RequestItem & Reply)[]; reorder: SupplierOrder[] }
export type SupplierOrder = { supplier_id: number; supplier: string; whatsapp: string; lines: { item_id: number; label: string; unit: string; qty: number }[] }
export type OrderDraft = { supplier: string; text: string; lines: SupplierOrder['lines']; wa_link: string | null }
export type ReceiveResult = {
  item_id: number
  balances: { showcase: number; godown: number; total: number }
  callbacks: (RequestItem & Reply)[]
}
export type Health = { ok: boolean; keys: { openai: boolean; groq: boolean; local_ai: boolean; google_tts: boolean } }
export type CustomerProfile = { id: number; name: string; phone: string | null; requests: RequestItem[] }
export type Insights = { days: number; turned_away_count: number; turned_away_value_inr: number; turned_away_unknown_count: number; called_back_count: number; called_back_value_inr: number; most_asked: { item: string; count: number }[]; shortages: number; deliveries: number }
export type SupplierProfile = { id: number; name: string; whatsapp: string; items: StockItem[] }

export function parseApiDate(value: string): Date {
  // The API stores timestamps as naive UTC, so give those values an explicit zone before parsing.
  return new Date(/(?:[zZ]|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`)
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response
  try { response = await fetch(`/api/${path}`, { ...options, headers: { 'Content-Type': 'application/json', ...options?.headers } }) }
  catch { throw new Error('Could not reach Munshi. Check your connection and try again.') }
  const data: unknown = await response.json().catch(() => ({}))
  if (!response.ok) {
    const body = data as { detail?: string }
    const statusMessage = response.status === 404 ? 'That record was not found.' : response.status === 409 ? 'This action is no longer available. Refresh and try again.' : response.status === 422 ? 'Please check the information and try again.' : body.detail || `Request failed (${response.status}).`
    throw new Error(statusMessage)
  }
  return data as T
}

export const getHealth = () => request<Health>('health')
export const interpret = (text: string, itemId?: number, alternatives?: string[]) =>
  request<Reply>('interpret', { method: 'POST', body: JSON.stringify({ text, item_id: itemId, ...(alternatives?.length ? { alternatives } : {}) }) })
export const confirm = (proposalId: number, idempotencyKey: string) => request<Reply>('confirm', { method: 'POST', body: JSON.stringify({ proposal_id: proposalId, idempotency_key: idempotencyKey }) })
export const cancel = (proposalId: number) => request<Reply>('cancel', { method: 'POST', body: JSON.stringify({ proposal_id: proposalId }) })
export const undoRequest = (id: number) => request<RequestItem>(`requests/${id}/undo`, { method: 'POST' })
export const markCalled = (id: number) => request<RequestItem>(`requests/${id}/called`, { method: 'POST' })
export const getRequests = () => request<RequestItem[]>('requests')
export const getItems = (query = '') => request<StockItem[]>(`items?q=${encodeURIComponent(query)}`)
export const getCustomers = () => request<CustomerProfile[]>('customers')
export const getInsights = () => request<Insights>('insights')
export const getSuppliers = () => request<SupplierProfile[]>('suppliers')
export const getBriefing = () => request<Briefing>('briefing')
export const getOrderDraft = (supplierId: number) => request<OrderDraft>(`orders/${supplierId}/draft`)
export const loadSampleData = () => request<{ loaded: boolean; items?: number }>('sample-data', { method: 'POST' })
export const receiveStock = (itemId: number, qty: number, location: 'showcase' | 'godown') =>
  request<ReceiveResult>('receive', { method: 'POST', body: JSON.stringify({ item_id: itemId, qty, location }) })
