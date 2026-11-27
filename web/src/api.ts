export type Reply = { reply_ta: string; reply_en: string; intent?: string; proposal?: { id: number; item_label: string; qty: number; unit: string; from: string; to: string }; candidates?: { item_id: number; label: string }[]; saved_request_id?: number }

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/${path}`, { ...options, headers: { 'Content-Type': 'application/json', ...options?.headers } })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`)
  return data as T
}

export const interpret = (text: string, itemId?: number) => request<Reply>('interpret', { method: 'POST', body: JSON.stringify({ text, item_id: itemId }) })
export const confirm = (proposalId: number) => request<Reply>('confirm', { method: 'POST', body: JSON.stringify({ proposal_id: proposalId, idempotency_key: crypto.randomUUID() }) })
export const cancel = (proposalId: number) => request<Reply>('cancel', { method: 'POST', body: JSON.stringify({ proposal_id: proposalId }) })
