export type Reply = {
  reply_ta: string
  reply_en: string
  intent?: string
  heard?: string // the guess Munshi used, when Chrome gave several
  proposal?: Proposal
  candidates?: { item_id: number; label: string }[]
  saved_request_id?: number
  wa_link?: string
  order_text?: string
  ok?: boolean
  balances?: { showcase: number; godown: number; total: number }
}
export type Proposal = { id: number; type: 'move' | 'bill' | 'add_item' | 'add_contact'; item_id?: number; item_label?: string; qty?: number; unit?: string; from?: string; to?: string; bill_id?: number; amount_inr?: number; kind?: 'customer' | 'supplier'; name?: string }
export type RequestItem = { id: number; customer: string | null; customer_phone: string | null; item_id: number | null; item: string; size: string | null; count: number; value_inr: number | null; status: 'waiting' | 'arrived' | 'called' | 'undone'; created_at: string; arrived_at: string | null; called_at: string | null }
export type StockItem = { id: number; name: string; size: string | null; label: string; unit: string; brand?: string | null; price_inr: number | null; reorder_level: number; supplier_id?: number | null; supplier: string | null; aliases?: string[]; showcase: number; godown: number; total: number; low: boolean }
export type Activity = { type: string; description: string; created_at: string; total_inr?: number; qty?: number; bill_id?: number; item_id?: number; from?: string; to?: string }
export type Briefing = Reply & { low_stock: StockItem[]; turned_away: RequestItem[]; turned_away_value_inr: number; turned_away_unknown_count: number; callbacks: (RequestItem & Reply)[]; reorder: SupplierOrder[]; sales_today_inr?: number; sales_yesterday_inr?: number; sales_change_percent?: number | null; sales_last_7_days?: { date: string; sales_inr: number }[]; recent_bills?: { id: number; total_inr: number; customer: string | null; completed_at: string | null }[]; recent_activity?: Activity[] }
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
export type BillLine = { id: number; item_id: number; item_name: string; item_size: string | null; label: string; unit: string; qty: number; unit_price_inr: number; amount_inr: number }
export type Bill = { id: number; status: 'draft' | 'completed'; customer_id: number | null; customer: string | null; total_inr: number; created_at: string; completed_at: string | null; lines: BillLine[] }
export type ItemInput = { name: string; size?: string | null; unit?: string; brand?: string | null; price_inr?: number | null; reorder_level?: number; supplier_id?: number | null; aliases?: string[]; showcase?: number; godown?: number }
export type ContactInput = { name: string; phone?: string | null; whatsapp?: string }
export type ShopSettings = { shop_name: string; phone: string; address: string; language: string; units: Record<string, string> }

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
    const statusMessage = body.detail || (response.status === 404 ? 'That record was not found.' : response.status === 409 ? 'This action is no longer available. Refresh and try again.' : response.status === 422 ? 'Please check the information and try again.' : `Request failed (${response.status}).`)
    throw new Error(statusMessage)
  }
  return data as T
}

export const getHealth = () => request<Health>('health')
export const getSettings = () => request<ShopSettings>('settings')
export const updateSettings = (data: ShopSettings) => request<ShopSettings>('settings', { method: 'PATCH', body: JSON.stringify(data) })
export const interpret = (text: string, itemId?: number, alternatives?: string[]) =>
  request<Reply>('interpret', { method: 'POST', body: JSON.stringify({ text, item_id: itemId, ...(alternatives?.length ? { alternatives } : {}) }) })
export const confirm = (proposalId: number, idempotencyKey: string) => request<Reply>('confirm', { method: 'POST', body: JSON.stringify({ proposal_id: proposalId, idempotency_key: idempotencyKey }) })
export const cancel = (proposalId: number) => request<Reply>('cancel', { method: 'POST', body: JSON.stringify({ proposal_id: proposalId }) })
export const undoRequest = (id: number) => request<RequestItem>(`requests/${id}/undo`, { method: 'POST' })
export const markCalled = (id: number) => request<RequestItem>(`requests/${id}/called`, { method: 'POST' })
export const getRequests = (query = '', status?: string) => request<RequestItem[]>(`requests?q=${encodeURIComponent(query)}${status ? `&status=${encodeURIComponent(status)}` : ''}`)
export const updateRequestStatus = (id: number, status: 'arrived' | 'called') => request<RequestItem>(`requests/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status }) })
export const createRequest = (data: { customer_id?: number | null; item_id?: number | null; item_text?: string; count: number }) => request<RequestItem>('requests', { method: 'POST', body: JSON.stringify(data) })
export const getRequest = (id: number) => request<RequestItem & { history: { from_status: string | null; to_status: string; created_at: string }[] }>(`requests/${id}`)
export const getItems = (query = '') => request<StockItem[]>(`items?q=${encodeURIComponent(query)}`)
export const getInventory = (query = '') => request<StockItem[]>(`inventory?q=${encodeURIComponent(query)}`)
export type AttentionItem = StockItem & { showcase_restock: boolean; supplier_reorder: boolean; showcase_restock_qty: number; supplier_reorder_qty: number; recommended_action: 'bring_from_godown' | 'reorder_from_supplier' | 'both' | 'none' }
export const getInventoryAttention = () => request<AttentionItem[]>('inventory/attention')
export type Movement = { id: number; item_id: number; item: string; from: string | null; to: string | null; qty: number; reason: string; created_at: string }
export const getMovements = (itemId?: number) => request<Movement[]>(`inventory/movements${itemId ? `?item_id=${itemId}` : ''}`)
export const transferStock = (itemId: number, qty: number, from: 'showcase' | 'godown', to: 'showcase' | 'godown') => request<Reply>('inventory/transfers', { method: 'POST', body: JSON.stringify({ item_id: itemId, qty, from, to }) })
export const createItem = (data: ItemInput) => request<StockItem>('items', { method: 'POST', body: JSON.stringify(data) })
export const updateItem = (id: number, data: Partial<ItemInput>) => request<StockItem>(`items/${id}`, { method: 'PATCH', body: JSON.stringify(data) })
export const getCustomers = (query = '') => request<CustomerProfile[]>(`customers?q=${encodeURIComponent(query)}`)
export const getInsights = () => request<Insights>('insights')
export const getSuppliers = (query = '') => request<SupplierProfile[]>(`suppliers?q=${encodeURIComponent(query)}`)
export const createCustomer = (data: ContactInput) => request<CustomerProfile>('customers', { method: 'POST', body: JSON.stringify(data) })
export const updateCustomer = (id: number, data: Partial<ContactInput>) => request<CustomerProfile>(`customers/${id}`, { method: 'PATCH', body: JSON.stringify(data) })
export const deleteCustomer = (id: number) => request<{ deleted: true; kind: 'customer'; id: number; detached: { requests: number; bills: number } }>(`customers/${id}`, { method: 'DELETE' })
export const createSupplier = (data: ContactInput) => request<SupplierProfile>('suppliers', { method: 'POST', body: JSON.stringify(data) })
export const updateSupplier = (id: number, data: Partial<ContactInput>) => request<SupplierProfile>(`suppliers/${id}`, { method: 'PATCH', body: JSON.stringify(data) })
export const deleteSupplier = (id: number) => request<{ deleted: true; kind: 'supplier'; id: number; detached: { items: number } }>(`suppliers/${id}`, { method: 'DELETE' })
export const getBills = () => request<Bill[]>('bills')
export const createBill = (data: { idempotency_key: string; customer_id?: number | null; lines: { item_id: number; qty: number }[] }) => request<Bill>('bills', { method: 'POST', body: JSON.stringify(data) })
export const getBill = (id: number) => request<Bill>(`bills/${id}`)
export const completeBill = (id: number) => request<Bill>(`bills/${id}/complete`, { method: 'POST' })
export const getBriefing = () => request<Briefing>('briefing')
export const getOrderDraft = (supplierId: number) => request<OrderDraft>(`orders/${supplierId}/draft`)
export const loadSampleData = () => request<{ status: 'loaded' | 'already_loaded' | 'failed'; loaded: boolean; counts?: { items: number; aliases: number; customers: number; suppliers: number; requests: number } }>('sample-data', { method: 'POST' })
export const receiveStock = (itemId: number, qty: number, location: 'showcase' | 'godown') =>
  request<ReceiveResult>('receive', { method: 'POST', body: JSON.stringify({ item_id: itemId, qty, location }) })
