import { authEnabled, authHeader, signOut } from './auth'

export type RecordId = string | number
export type Reply = {
  export_file?: { module: ExportModule; format: 'csv' | 'xlsx' }
  staged?: boolean
  reply_ta: string
  reply_en: string
  intent?: string
  heard?: string // the guess Munshi used, when Chrome gave several
  table?: { columns: string[]; rows: (string | number | null)[][] } // rows straight from the shop query, shown as a table/chart
  not_understood?: boolean // the counter rules could not use the sentence; Ask Munshi gets a try
  proposal?: Proposal
  candidates?: { item_id: RecordId; label: string }[]
  saved_request_id?: RecordId
  wa_link?: string
  order_text?: string
  ok?: boolean
  balances?: { showcase: number; godown: number; total: number }
}
export type Proposal = { id: RecordId; lines?: { item_id: RecordId; item_label: string; qty: number; unit: string }[]; type: 'move' | 'shortage' | 'bill' | 'purchase' | 'add_item' | 'add_contact' | 'payment' | 'credit_policy' | 'product_change' | 'voice_operations'; item_id?: RecordId; item_label?: string; qty?: number; unit?: string; from?: string; to?: string; bill_id?: RecordId; purchase_id?: RecordId; customer_id?: RecordId; amount_inr?: number; method?: string; policy_type?: 'weekly' | 'monthly'; kind?: 'customer' | 'supplier'; name?: string }
export type RequestItem = { id: RecordId; customer: string | null; customer_phone: string | null; item_id: RecordId | null; item: string; size: string | null; count: number | null; value_inr: number | null; status: 'waiting' | 'arrived' | 'called' | 'undone'; created_at: string; arrived_at: string | null; called_at: string | null }
export type StockItem = { hsn_code?: string | null; wholesale_price?: number | null; id: RecordId; name: string; size: string | null; label: string; unit: string; brand?: string | null; price_inr: number | null; tax_rate?: number | null; reorder_level: number; supplier_id?: RecordId | null; supplier: string | null; aliases?: string[]; showcase: number; godown: number; total: number; low: boolean }
export type Activity = { type: string; description: string; created_at: string; total_inr?: number; qty?: number; bill_id?: RecordId; item_id?: RecordId; from?: string; to?: string }
export type Briefing = Reply & { low_stock: StockItem[]; turned_away: RequestItem[]; turned_away_value_inr: number; turned_away_unknown_count: number; callbacks: (RequestItem & Reply)[]; reorder: SupplierOrder[]; sales_today_inr?: number; sales_yesterday_inr?: number; sales_change_percent?: number | null; sales_last_7_days?: { date: string; sales_inr: number }[]; recent_bills?: { id: RecordId; total_inr: number; customer: string | null; completed_at: string | null }[]; recent_activity?: Activity[] }
export type SupplierOrder = { supplier_id: RecordId; supplier: string; whatsapp: string; lines: { item_id: RecordId; label: string; unit: string; qty: number }[] }
export type OrderDraft = { supplier: string; text: string; lines: SupplierOrder['lines']; wa_link: string | null }
export type ReceiveResult = {
  item_id: RecordId
  balances: { showcase: number; godown: number; total: number }
  callbacks: (RequestItem & Reply)[]
}
export type Health = { ok: boolean; keys: { openai: boolean; groq: boolean; local_ai: boolean; google_tts: boolean; gemini?: boolean; elevenlabs?: boolean; sarvam?: boolean; krisp?: boolean; voice_stt_provider?: string; voice_stt_ready?: boolean; voice_tts_ready?: boolean } }
export type CustomerProfile = { id: RecordId; name: string; phone: string | null; phone_consent_at?: string | null; requests: RequestItem[] }
export type Insights = { days: number; turned_away_count: number; turned_away_value_inr: number; turned_away_unknown_count: number; called_back_count: number; called_back_value_inr: number; most_asked: { item: string; count: number }[]; shortages: number; deliveries: number }
export type SalesBillRow = { id: RecordId; bill_number: string; bill_date: string; bill_type: 'cash' | 'credit'; payment_status: string; grand_total: number; tax_total: number; customer: string | null }
export type SalesInsights = { period_days: number; start: string; end: string; granularity: 'day' | 'month'; total_sales_inr: number; completed_bill_count: number; average_bill_inr: number; tax_total_inr: number; cash_sales_inr: number; credit_sales_inr: number; sales_by_day: { date: string; sales_inr: number; completed_bill_count: number }[]; best_selling: { product_id: RecordId; product_name: string; units_sold: number; sales_inr: number }[]; product_performance: { product_id: RecordId; product_name: string; unit: string; units_sold: number; sales_inr: number; stock: number }[]; sales_by_category: { category_id: RecordId | null; category_name: string; completed_bill_count: number; units_sold: number; sales_inr: number }[]; bills: SalesBillRow[] }
export type Balances = { total_receivable_inr: number; total_payable_inr: number; customers: { id: RecordId; name: string; outstanding: number; open_bills: number }[]; suppliers: { id: RecordId; name: string; outstanding: number; open_bills: number }[] }
export type FinanceSummary = { opening_set: boolean; opening_capital: number | null; opened_at: string | null; capital_balance: number; cash_inflows: number; cash_outflows: number; period_start: string; period_end_exclusive: string; sales_before_tax: number; sales_tax: number; known_cost_of_goods_sold: number; unknown_cost_sold_quantity: number; expenses: number; profit_on_known_costs: number; profit_is_incomplete: boolean }
export type FinanceLedgerEntry = { id: RecordId; entry_type: string; amount: number; description: string; category: string | null; occurred_at: string; direction: 'in' | 'out' }
export type ExportModule = 'all' | 'products' | 'customers' | 'suppliers' | 'inventory' | 'lots' | 'sales' | 'purchases' | 'payments' | 'requests'
export type MonthlyReport = { period_start: string; period_end_exclusive: string; posted_sales_inr: number; posted_bill_count: number; customer_request_count: number; fulfilled_request_count: number; estimated_request_value_inr: number; request_value_unknown_count: number; receipt_count: number; products_received: number; units_received: number; shortage_count: number; sales_recovered_from_requests_inr: number | null; reorders_in_time_count: number | null; request_value_basis: string }
export type SupplierProfile = { id: RecordId; name: string; whatsapp: string | null; items: (StockItem & { quoted_price?: number | null })[] }
export type SupplierProductMapping = { id: RecordId; supplier_id: RecordId; product_id: RecordId; supplier_product_name: string | null; supplier_product_code: string | null; quoted_price: number | null; currency_code: string; moq: number | null; lead_time_days: number | null; availability_status?: string | null; last_verified_at: string | null }
export type SupplierQuote = { id: RecordId; price: number; unit: string; observed_at: string; effective_at?: string | null; source_type: string; source_ref?: string | null; verification_status: string }
export type BillLine = { hsn_code_snapshot?: string | null; price_tier?: 'retail' | 'wholesale'; id: RecordId; item_id: RecordId; item_name: string; brand_snapshot?: string | null; item_size: string | null; label: string; unit: string; qty: number; unit_price_inr: number; amount_inr: number; tax?: number; tax_rate_snapshot?: number | null }
export type Bill = { id: RecordId; status: 'draft' | 'completed' | 'cancelled'; customer_id: RecordId | null; customer: string | null; total_inr: number; created_at: string; completed_at: string | null; bill_type?: 'cash' | 'credit'; payment_status?: string; tax_total?: number; bill_number?: string; lines: BillLine[] }
export type ItemInput = { hsn_code?: string | null; wholesale_price?: number | null; tax_rate?: number | null; name: string; brand: string; size?: string | null; unit?: string; price_inr?: number | null; reorder_level?: number; supplier_id?: RecordId | null; aliases?: string[]; showcase?: number; godown?: number }
export type ContactInput = { name: string; phone?: string | null; whatsapp?: string; phone_consent?: boolean }
export type ShopSettings = { shop_name: string; phone: string | null; address: string | null; gstin?: string | null; owner_whatsapp?: string | null; default_reorder_level?: number; confirm_quantity_above?: number; language: string; units: Record<string, string> }
export type CatalogueProduct = { hsn_code?: string | null; wholesale_price?: number | null; id: RecordId; name: string; brand: string | null; variant: string | null; product_code: string | null; category_id: RecordId | null; size_value: number | null; size_unit: string | null; base_unit: string; reorder_level: number; description: string | null; current_selling_price: number | null; tax_rate?: number | null; status: 'active' | 'inactive' | 'archived' }
export type Category = { id: RecordId; name: string; parent_id: RecordId | null }
export type PurchaseLine = { hsn_code_snapshot?: string | null; id: RecordId; product_id: RecordId; product_name_snapshot?: string; brand_snapshot?: string | null; description_snapshot: string; quantity: number; unit: string; unit_cost: number; discount: number; tax: number; tax_rate_snapshot?: number | null; line_total: number; received_quantity: number }
export type PurchaseBill = { id: RecordId; supplier_id: RecordId; bill_number: string | null; bill_date: string; due_date: string | null; payment_terms_snapshot?: 'cash' | 'credit' | null; status: 'draft' | 'posted' | 'cancelled'; subtotal: number; discount_total: number; tax_total: number; grand_total: number; lines: PurchaseLine[] }
export type ImportPreview = { id: RecordId; module: string; contract_version: string; status: 'ready' | 'invalid'; counts: { total: number; valid: number; invalid: number }; rows: { row_number: number; data: Record<string, unknown>; status: 'valid' | 'invalid'; errors: string[] }[] }
export type ReminderStatus = 'pending' | 'snoozed' | 'completed' | 'cancelled'
export type Reminder = { id: RecordId; linked_entity_type: string | null; linked_entity_id: RecordId | null; reason: string; due_at: string; status: ReminderStatus; snoozed_until: string | null; completed_at: string | null; created_at: string; is_due: boolean }
export type ReminderHistory = { id: RecordId; action: string; previous_state: Record<string, unknown> | null; new_state: Record<string, unknown> | null; actor_id: RecordId | null; created_at: string }
export type AuditEvent = { id: RecordId; event_type: string; entity_type: string; entity_id: RecordId; description: string | null; before_state: Record<string, unknown> | null; after_state: Record<string, unknown> | null; metadata: Record<string, unknown>; correlation_id: RecordId | null; created_at: string }
export type AuditPage = { items: AuditEvent[]; total: number; limit: number; offset: number }
export type ProductInformation = CatalogueProduct & {
  category_name: string | null
  aliases: { alias: string; language: string | null; source: string }[]
  locations: { id: RecordId; name: string; quantity: number }[]
  batches: { id: RecordId; supplier: string | null; lot_number?: string | null; received_at: string; expiry_date: string | null; received_quantity: number; remaining_quantity: number; unit: string; unit_cost_snapshot: number | null; status: string; location: string }[]
  lot_guidance: { policy: 'fefo' | 'fifo' | 'lifo'; stock_rotation: boolean; expiry: boolean; available_lot_count: number; recommendation_reason: 'expiry' | 'arrival_date' | null; recommended_lot: { id: RecordId; expiry_date: string | null; received_at: string; remaining_quantity: number; unit: string } | null }
  suppliers: { id: RecordId; name: string; supplier_product_name: string | null; quoted_price: number | null; currency_code: string; moq: number | null; lead_time_days: number | null; last_verified_at: string | null }[]
  purchase_history: { bill_id: RecordId; bill_number: string | null; bill_date: string; status: string; supplier_id: RecordId; supplier: string; quantity: number; unit: string; unit_cost: number; received_quantity: number }[]
  price_history: { old_price: number | null; new_price: number; effective_at: string; source: string | null }[]
  movements: Movement[]
  sales_by_day: { date: string; units: number; revenue_inr: number }[]
  granularity: 'day' | 'month'; start: string; end: string; avg_purchase_cost: number | null
  sales_history: { bill_id: RecordId; bill_number: string; bill_date: string; bill_type: 'cash' | 'credit'; customer: string | null; quantity: number; unit: string; unit_price: number; tax: number; line_total: number }[]
  sales: { units_sold: number; revenue: number; known_cost_units: number; unknown_cost_units: number; known_cogs: number; known_cost_revenue: number; unknown_cost_revenue: number; period_days: number; velocity_per_day: number; days_of_stock: number | null; classification: 'selling' | 'no_sales_in_stock' | 'no_sales_out_of_stock'; gross_profit_on_known_cost: number }
  stock_investment: { known_cost_inr: number; unknown_cost_quantity: number }
}

export function parseApiDate(value: string): Date {
  // The API stores timestamps as naive UTC, so give those values an explicit zone before parsing.
  return new Date(/(?:[zZ]|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`)
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response
  try { response = await fetch(`/api/${path}`, { ...options, headers: { 'Content-Type': 'application/json', ...(await authHeader()), ...options?.headers } }) }
  catch { throw new Error('Could not reach Munshi. Check your connection and try again.') }
  const data: unknown = await response.json().catch(() => ({}))
  if (response.status === 401 && authEnabled()) void signOut() // expired session: back to the login screen
  if (!response.ok) {
    const body = data as { detail?: string }
    const statusMessage = body.detail || (response.status === 404 ? 'That record was not found.' : response.status === 409 ? 'This action is no longer available. Refresh and try again.' : response.status === 422 ? 'Please check the information and try again.' : `Request failed (${response.status}).`)
    throw new Error(statusMessage)
  }
  return data as T
}

export type Me = { auth: boolean; role: 'owner' | 'staff'; email: string | null }
export type TeamMember = { id: string; email: string | null; role: 'owner' | 'staff'; status: 'active' | 'invited' | 'disabled' }
export const getMe = () => request<Me>('auth/me')
export const getTeam = () => request<TeamMember[]>('team')
export const inviteStaff = (email: string) => request<{ email: string; status: string }>('team/invite', { method: 'POST', body: JSON.stringify({ email }) })
export const removeStaff = (id: string) => request<{ ok: boolean }>(`team/${id}`, { method: 'DELETE' })
export const getHealth = () => request<Health>('health')
export const getSettings = () => request<ShopSettings>('settings')
export const updateSettings = (data: Partial<Omit<ShopSettings, 'language' | 'units'>>) => request<ShopSettings>('settings', { method: 'PATCH', body: JSON.stringify(data) })
export const interpret = (text: string, itemId?: RecordId, alternatives?: string[], idempotencyKey?: string) =>
  request<Reply>('interpret', { method: 'POST', headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
    body: JSON.stringify({ text, item_id: itemId, ...(alternatives?.length ? { alternatives } : {}) }) })
export const askMunshi = (text: string, sessionId?: string) =>
  request<Reply & { session_id: string }>('ask', { method: 'POST', body: JSON.stringify({ text, session_id: sessionId }) })
export async function transcribeAudio(audio: Blob): Promise<{ text: string }> {
  let response: Response
  try {
    response = await fetch('/api/stt', { method: 'POST', headers: { 'Content-Type': audio.type || 'audio/webm', ...(await authHeader()) }, body: audio })
  } catch {
    throw new Error('Could not reach the speech service. Check your connection and try again.')
  }
  const data = await response.json().catch(() => ({})) as { text?: string; detail?: string }
  if (!response.ok) throw new Error(data.detail || `Speech transcription failed (${response.status}).`)
  return { text: data.text?.trim() ?? '' }
}
// Natural spoken reply from Sarvam (/api/tts); the caller falls back to the browser voice on any error.
export async function fetchSpeech(text: string, language: string, pace?: number): Promise<Blob> {
  const response = await fetch('/api/tts', { method: 'POST', headers: { 'Content-Type': 'application/json', ...(await authHeader()) }, body: JSON.stringify({ text: text.slice(0, 2500), language, ...(pace ? { pace } : {}) }) })
  if (!response.ok) throw new Error(`Spoken reply failed (${response.status}).`)
  return response.blob()
}
export const confirm = (proposalId: RecordId, idempotencyKey: string) => request<Reply>('confirm', { method: 'POST', body: JSON.stringify({ proposal_id: proposalId, idempotency_key: idempotencyKey }) })
export const cancel = (proposalId: RecordId) => request<Reply>('cancel', { method: 'POST', body: JSON.stringify({ proposal_id: proposalId }) })
export const undoRequest = (id: RecordId) => request<RequestItem>(`requests/${id}/undo`, { method: 'POST' })
export const markCalled = (id: RecordId) => request<RequestItem>(`requests/${id}/called`, { method: 'POST' })
export const getRequests = (query = '', status?: string) => request<RequestItem[]>(`requests?q=${encodeURIComponent(query)}${status ? `&status=${encodeURIComponent(status)}` : ''}`)
export const updateRequestStatus = (id: RecordId, status: 'arrived' | 'called') => request<RequestItem>(`requests/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status }) })
export const createRequest = (data: { customer_id?: RecordId | null; item_id?: RecordId | null; item_text?: string; count?: number | null }) => request<RequestItem>('requests', { method: 'POST', body: JSON.stringify(data) })
export const getRequest = (id: RecordId) => request<RequestItem & { history: { from_status: string | null; to_status: string; created_at: string }[] }>(`requests/${id}`)
export const getItems = (query = '') => request<StockItem[]>(`items?q=${encodeURIComponent(query)}`)
export const getInventory = (query = '') => request<StockItem[]>(`inventory?q=${encodeURIComponent(query)}`)
export type AttentionItem = StockItem & { showcase_restock: boolean; supplier_reorder: boolean; showcase_restock_qty: number; supplier_reorder_qty: number; recommended_action: 'bring_from_godown' | 'reorder_from_supplier' | 'both' | 'none' }
export const getInventoryAttention = () => request<AttentionItem[]>('inventory/attention')
export type Movement = { id: RecordId; item_id: RecordId; item: string; brand?: string | null; from: string | null; to: string | null; qty: number; reason: string; created_at: string }
export const getMovements = (itemId?: RecordId) => request<Movement[]>(`inventory/movements${itemId ? `?item_id=${itemId}` : ''}`)
export const voidUnpaidBill = (id: RecordId, reason: string, key: string) => request(`bills/${id}/void`, { method: 'POST', headers: { 'Idempotency-Key': key }, body: JSON.stringify({ reason, owner_approved: true }) })
export const reverseUnallocatedPayment = (id: RecordId, reason: string, key: string) => request(`payments/${id}/reverse`, { method: 'POST', headers: { 'Idempotency-Key': key }, body: JSON.stringify({ reason, owner_approved: true }) })
export const correctReceipt = (id: RecordId, quantity: number, reason: string, key: string) => request<{ delta?: number; replayed: boolean }>(`inventory/receipts/${id}/correct`, { method: 'POST', headers: { 'Idempotency-Key': key }, body: JSON.stringify({ quantity, reason, owner_approved: true }) })
export const transferStock = (itemId: RecordId, qty: number, from: 'showcase' | 'godown', to: 'showcase' | 'godown') => request<Reply>('inventory/transfers', { method: 'POST', body: JSON.stringify({ item_id: itemId, qty, from, to }) })
export const createItem = (data: ItemInput) => request<StockItem>('items', { method: 'POST', body: JSON.stringify(data) })
export const updateItem = (id: RecordId, data: Partial<ItemInput>) => request<StockItem>(`items/${id}`, { method: 'PATCH', body: JSON.stringify(data) })
export const getCustomers = (query = '') => request<CustomerProfile[]>(`customers?q=${encodeURIComponent(query)}`)
export const getInsights = () => request<Insights>('insights')
export const getSalesInsights = (days = 7) => request<SalesInsights>(`sales-insights?days=${days}`)
export const getSalesRange = (start: string, end: string) => request<SalesInsights>(`sales-insights?start=${start}&end=${end}`)
export const getBalances = () => request<Balances>('payments/summary')
export const getFinanceSummary = (year?: number, month?: number, allTime = false) => request<FinanceSummary>(`finance/summary?${year && month ? `year=${year}&month=${month}&` : ''}all_time=${allTime}`)
export const getFinanceLedger = () => request<FinanceLedgerEntry[]>('finance/ledger')
export const setOpeningCapital = (amount: number, occurred_at: string) => request<{ id: RecordId; entry_type: 'opening'; amount: number; occurred_at: string }>('finance/opening-capital', { method: 'POST', body: JSON.stringify({ amount, occurred_at }) })
export const createFinanceEntry = (data: { entry_type: 'contribution' | 'withdrawal' | 'expense'; amount: number; reason: string; category?: string; occurred_at: string }) => request<FinanceLedgerEntry>('finance/entries', { method: 'POST', body: JSON.stringify(data) })
export const getMonthlyReport = (year: number, month: number) => request<MonthlyReport>(`monthly-report?year=${year}&month=${month}`)
export const getSuppliers = (query = '') => request<SupplierProfile[]>(`suppliers?q=${encodeURIComponent(query)}`)
export const getSupplierProductMappings = (supplierId: RecordId) => request<SupplierProductMapping[]>(`suppliers/${supplierId}/products`)
export const createSupplierProductMapping = (supplierId: RecordId, data: { product_id: RecordId; supplier_product_name?: string; supplier_product_code?: string; quoted_price?: number | null; currency_code?: string; moq?: number | null; lead_time_days?: number | null }) => request<SupplierProductMapping>(`suppliers/${supplierId}/products`, { method: 'POST', body: JSON.stringify(data) })
export const getSupplierQuotes = (mappingId: RecordId) => request<SupplierQuote[]>(`suppliers/product-mappings/${mappingId}/quotes`)
export const addSupplierQuote = (mappingId: RecordId, data: { price: number; unit: string; source_type?: string; source_ref?: string | null }) => request<SupplierQuote>(`suppliers/product-mappings/${mappingId}/quotes`, { method: 'POST', body: JSON.stringify(data) })
export const createCustomer = (data: ContactInput) => request<CustomerProfile>('customers', { method: 'POST', body: JSON.stringify(data) })
export const updateCustomer = (id: RecordId, data: Partial<ContactInput>) => request<CustomerProfile>(`customers/${id}`, { method: 'PATCH', body: JSON.stringify(data) })
export const deleteCustomer = (id: RecordId) => request<{ disabled: true; kind: 'customer'; id: RecordId }>(`customers/${id}`, { method: 'DELETE' })
export const createSupplier = (data: ContactInput) => request<SupplierProfile>('suppliers', { method: 'POST', body: JSON.stringify(data) })
export const updateSupplier = (id: RecordId, data: Partial<ContactInput>) => request<SupplierProfile>(`suppliers/${id}`, { method: 'PATCH', body: JSON.stringify(data) })
export const deleteSupplier = (id: RecordId) => request<{ disabled: true; kind: 'supplier'; id: RecordId }>(`suppliers/${id}`, { method: 'DELETE' })
export const getBills = () => request<Bill[]>('bills')
export const createBill = (data: { idempotency_key: string; customer_id?: RecordId | null; bill_type?: 'cash' | 'credit'; lines: { item_id: RecordId; qty: number; price_tier?: 'retail' | 'wholesale'; tax_percent?: number }[] }) => request<Bill>('bills', { method: 'POST', body: JSON.stringify(data) })
export const getBill = (id: RecordId) => request<Bill>(`bills/${id}`)
export const completeBill = (id: RecordId) => request<Bill>(`bills/${id}/complete?owner_approved=true`, { method: 'POST' })
export const cancelBill = (id: RecordId) => request<Bill>(`bills/${id}/cancel`, { method: 'POST' })
export const getBriefing = () => request<Briefing>('briefing')
export const getOrderDraft = (supplierId: RecordId) => request<OrderDraft>(`orders/${supplierId}/draft`)
export const loadSampleData = () => request<{ status: 'loaded' | 'already_loaded' | 'failed'; loaded: boolean; counts?: { items: number; aliases: number; customers: number; suppliers: number; requests: number } }>('sample-data', { method: 'POST' })
export const receiveStock = (itemId: RecordId, qty: number, location: 'showcase' | 'godown', idempotencyKey: string, lot?: { lot_number?: string | null; unit_cost?: number | null; expiry_date?: string | null; purchase_bill_line_id?: RecordId | null; supplier_id?: RecordId | null }) =>
  request<ReceiveResult>('receive', { method: 'POST', body: JSON.stringify({ item_id: itemId, qty, location, idempotency_key: idempotencyKey, owner_approved: true, ...lot }) })
export const getCatalogue = (query = '', status = 'active') => request<CatalogueProduct[]>(`catalogue/products?q=${encodeURIComponent(query)}&status=${status}`)
export const getCategories = () => request<Category[]>('catalogue/categories')
export const createCategory = (name: string) => request<Category>('catalogue/categories', { method: 'POST', body: JSON.stringify({ name }) })
export const createCatalogueProduct = (data: Partial<CatalogueProduct> & { name: string; base_unit: string; aliases?: string[] }) => request<CatalogueProduct>('catalogue/products', { method: 'POST', body: JSON.stringify(data) })
export const updateCatalogueProduct = (id: RecordId, data: Partial<CatalogueProduct>) => request<CatalogueProduct>(`catalogue/products/${id}`, { method: 'PATCH', body: JSON.stringify(data) })
export const getPriceHistory = (id: RecordId) => request<{ old_price: number | null; new_price: number; effective_at: string; source: string }[]>(`catalogue/products/${id}/price-history`)
export const changeSellingPrice = (id: RecordId, price: number) => request<CatalogueProduct>(`catalogue/products/${id}/price`, { method: 'POST', body: JSON.stringify({ price }) })
export const getPurchases = () => request<PurchaseBill[]>('purchases')
export const getPurchase = (id: RecordId) => request<PurchaseBill>(`purchases/${id}`)
export const createPurchase = (data: { supplier_id: RecordId; bill_number?: string; bill_date: string; due_date?: string | null; payment_terms_snapshot?: string | null; lines: { product_id: RecordId; quantity: number; unit: string; unit_cost: number; discount?: number; tax?: number; tax_percent?: number }[] }) => request<PurchaseBill>('purchases', { method: 'POST', body: JSON.stringify(data) })
export const postPurchase = (id: RecordId, paymentMethod?: string) => request<PurchaseBill>(`purchases/${id}/post?owner_approved=true${paymentMethod ? `&payment_method=${encodeURIComponent(paymentMethod)}` : ''}`, { method: 'POST' })
export const cancelPurchase = (id: RecordId) => request<PurchaseBill>(`purchases/${id}/cancel?owner_approved=true`, { method: 'POST' })
export type Payment = { id: RecordId; counterparty_type: 'customer' | 'supplier'; customer_id: RecordId | null; supplier_id: RecordId | null; direction: 'in' | 'out'; amount: number; method: string; paid_at: string; reference: string | null; status: 'posted' | 'reversed'; allocated_amount: number; unallocated_amount: number; allocated_at?: string }
export type BillPayment = { id: RecordId; amount: number; method: string; paid_at: string; reference: string | null; allocated_amount: number; allocated_at: string }
export type CreditOutstanding = { customer_id: RecordId; customer_name: string; invoiced: number; paid: number; outstanding: number; policy: { id: RecordId; policy_type: 'none' | 'weekly' | 'monthly'; limit_amount: number; period_timezone: string; effective_from: string; effective_to: string | null; status: string } | null; bills: { bill_id: RecordId; bill_number: string; bill_date: string; total: number; paid: number; outstanding: number }[] }
export type SupplierOutstanding = { supplier_id: RecordId; supplier_name: string; invoiced: number; paid: number; outstanding: number; bills: { bill_id: RecordId; bill_number: string; bill_date: string; total: number; paid: number; outstanding: number }[] }
export const getPayments = (counterpartyType?: 'customer' | 'supplier', counterpartyId?: RecordId) => {
  const params = new URLSearchParams()
  if (counterpartyType) params.set('counterparty_type', counterpartyType)
  if (counterpartyId) params.set('counterparty_id', String(counterpartyId))
  return request<Payment[]>(`payments${params.size ? `?${params}` : ''}`)
}
export const recordPayment = (data: { counterparty_type: 'customer' | 'supplier'; customer_id?: RecordId; supplier_id?: RecordId; direction: 'in' | 'out'; amount: number; method: string; paid_at: string; reference?: string }, idempotencyKey: string) =>
  request<Payment>('payments', { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey }, body: JSON.stringify({ ...data, owner_approved: true }) })
export const allocatePayment = (paymentId: RecordId, allocations: { bill_id: RecordId; amount: number }[], idempotencyKey: string) =>
  request<{ payment_id: RecordId; unallocated_amount: number; replayed: boolean }>(`payments/${paymentId}/allocations`, { method: 'POST', headers: { 'Idempotency-Key': idempotencyKey }, body: JSON.stringify({ allocations, owner_approved: true }) })
export const getCustomerOutstanding = (id: RecordId) => request<CreditOutstanding>(`payments/customers/${id}/outstanding`)
export const getSupplierOutstanding = (id: RecordId) => request<SupplierOutstanding>(`payments/suppliers/${id}/outstanding`)
export const getBillPayments = (id: RecordId) => request<BillPayment[]>(`payments/bills/${id}`)
export const getPurchaseBillPayments = (id: RecordId) => request<BillPayment[]>(`payments/purchase-bills/${id}`)
export type CreditPolicy = NonNullable<CreditOutstanding['policy']>
export const getCustomerCredit = (id: RecordId) => request<CreditOutstanding>(`credit/customers/${id}`)
export const setCustomerCreditPolicy = (id: RecordId, data: { policy_type: CreditPolicy['policy_type']; limit_amount: number; period_timezone: string }, idempotencyKey: string) =>
  request<CreditPolicy>(`credit/customers/${id}/policy`, { method: 'PUT', headers: { 'Idempotency-Key': idempotencyKey }, body: JSON.stringify({ ...data, owner_approved: true }) })
export const getReminders = (status: 'active' | 'due' | 'upcoming' | 'completed' | 'cancelled' | 'all' = 'active') =>
  request<Reminder[]>(`reminders?status=${status}`)
export const createReminder = (data: { reason: string; due_at: string; linked_entity_type?: string | null; linked_entity_id?: RecordId | null }) =>
  request<Reminder>('reminders', { method: 'POST', body: JSON.stringify(data) })
export const updateReminder = (id: RecordId, data: { reason?: string; due_at?: string }) =>
  request<Reminder>(`reminders/${id}`, { method: 'PATCH', body: JSON.stringify(data) })
export const snoozeReminder = (id: RecordId, snoozed_until: string) =>
  request<Reminder>(`reminders/${id}/snooze`, { method: 'POST', body: JSON.stringify({ snoozed_until }) })
export const completeReminder = (id: RecordId) => request<Reminder>(`reminders/${id}/complete`, { method: 'POST' })
export const cancelReminder = (id: RecordId) => request<Reminder>(`reminders/${id}/cancel`, { method: 'POST' })
export const getReminderHistory = (id: RecordId) => request<ReminderHistory[]>(`reminders/${id}/history`)
export const getAuditEvents = (query = '', eventType = '', limit = 50, offset = 0) => {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (query.trim()) params.set('q', query.trim())
  if (eventType.trim()) params.set('event_type', eventType.trim())
  return request<AuditPage>(`logs?${params}`)
}
export const getProductInformation = (id: RecordId, range?: { start: string; end: string }) =>
  request<ProductInformation>(`products/${id}/intelligence?${range ? `start=${range.start}&end=${range.end}` : 'days=30'}`)
export async function previewImport(module: 'products' | 'customers' | 'suppliers', file: File): Promise<ImportPreview> {
  let response: Response
  try { response = await fetch(`/api/data/imports/${module}/preview?file_name=${encodeURIComponent(file.name)}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream', ...(await authHeader()) }, body: file }) }
  catch { throw new Error('Could not reach Munshi. Check your connection and try again.') }
  const data = await response.json().catch(() => ({})) as { detail?: string }
  if (!response.ok) throw new Error(data.detail || `Import preview failed (${response.status}).`)
  return data as ImportPreview
}
export const commitImport = (id: RecordId) => request<{ id: RecordId; status: 'committed'; counts: Record<string, number> }>(`data/imports/${id}/commit`, { method: 'POST' })
export async function downloadExport(module: ExportModule, format: 'csv' | 'xlsx') {
  let response: Response
  try { response = await fetch(`/api/data/exports/${module}?format=${format}`, { headers: await authHeader() }) }
  catch { throw new Error('Could not reach Munshi. Check your connection and try again.') }
  if (!response.ok) { const data = await response.json().catch(() => ({})) as { detail?: string }; throw new Error(data.detail || `Export failed (${response.status}).`) }
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a'); anchor.href = url; anchor.download = `${module}.${format}`; anchor.click(); URL.revokeObjectURL(url)
}
