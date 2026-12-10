import { createContext, useCallback, useContext, useRef, useState, type FormEvent, type ReactNode } from 'react'

type DialogRequest =
  | { mode: 'confirm'; title: string; message: string; confirmLabel?: string; destructive?: boolean; resolve: (value: boolean) => void }
  | { mode: 'input'; title: string; message?: string; label: string; initialValue?: string; confirmLabel?: string; validate?: (value: string) => string | null; resolve: (value: string | null) => void }

type DialogApi = {
  confirm: (options: Omit<Extract<DialogRequest, { mode: 'confirm' }>, 'mode' | 'resolve'>) => Promise<boolean>
  prompt: (options: Omit<Extract<DialogRequest, { mode: 'input' }>, 'mode' | 'resolve'>) => Promise<string | null>
  notify: (message: string, kind?: 'success' | 'error') => void
}
const DialogContext = createContext<DialogApi | null>(null)

export function useDialogs() {
  const value = useContext(DialogContext)
  if (!value) throw new Error('useDialogs must be used within DialogProvider')
  return value
}

export function DialogProvider({ children }: { children: ReactNode }) {
  const [dialog, setDialog] = useState<DialogRequest | null>(null)
  const [inputValue, setInputValue] = useState('')
  const [validation, setValidation] = useState('')
  const [notifications, setNotifications] = useState<{ id: number; message: string; kind: 'success' | 'error' }[]>([])
  const [submitting, setSubmitting] = useState(false)
  const pendingRef = useRef(false)

  const confirm = useCallback((options: Omit<Extract<DialogRequest, { mode: 'confirm' }>, 'mode' | 'resolve'>) =>
    new Promise<boolean>(resolve => { if (pendingRef.current) { resolve(false); return } pendingRef.current = true; setDialog({ ...options, mode: 'confirm', resolve }) }), [])
  const prompt = useCallback((options: Omit<Extract<DialogRequest, { mode: 'input' }>, 'mode' | 'resolve'>) =>
    new Promise<string | null>(resolve => {
      if (pendingRef.current) { resolve(null); return }
      pendingRef.current = true
      setInputValue(options.initialValue ?? '')
      setValidation('')
      setDialog({ ...options, mode: 'input', resolve })
    }), [])
  const notify = useCallback((message: string, kind: 'success' | 'error' = 'success') => {
    const id = Date.now() + Math.random()
    setNotifications(current => [...current, { id, message, kind }])
    window.setTimeout(() => setNotifications(current => current.filter(item => item.id !== id)), 4500)
  }, [])

  function close(value: boolean | string | null) {
    if (!dialog) return
    if (dialog.mode === 'confirm') dialog.resolve(value === true)
    else dialog.resolve(typeof value === 'string' ? value : null)
    setDialog(null)
    pendingRef.current = false
    setSubmitting(false)
    setValidation('')
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!dialog || dialog.mode !== 'input') return
    const problem = dialog.validate?.(inputValue) ?? null
    if (problem) { setValidation(problem); return }
    close(inputValue)
  }

  const api: DialogApi = { confirm, prompt, notify }
  return <DialogContext.Provider value={api}>
    {children}
    {dialog && <div className="munshi-dialog-backdrop" onMouseDown={event => { if (event.target === event.currentTarget && !submitting) close(null) }}>
      <section className="munshi-dialog" role="dialog" aria-modal="true" aria-labelledby="munshi-dialog-title">
        <h2 id="munshi-dialog-title">{dialog.title}</h2>
        {dialog.message && <p>{dialog.message}</p>}
        {dialog.mode === 'input' ? <form onSubmit={submit}>
          <label className="munshi-dialog-label">{dialog.label}
            <input autoFocus value={inputValue} onChange={event => { setInputValue(event.target.value); setValidation('') }} />
          </label>
          {validation && <p className="munshi-dialog-error" role="alert">{validation}</p>}
          <div className="munshi-dialog-actions">
            <button type="button" className="refresh" disabled={submitting} onClick={() => close(null)}>Cancel</button>
            <button type="submit" className="primary-action" disabled={submitting}>{dialog.confirmLabel ?? 'Save'}</button>
          </div>
        </form> : <div className="munshi-dialog-actions">
          <button type="button" className="refresh" onClick={() => close(false)}>Cancel</button>
          <button type="button" className={dialog.destructive ? 'contact-delete' : 'primary-action'} onClick={() => close(true)}>{dialog.confirmLabel ?? 'Confirm'}</button>
        </div>}
      </section>
    </div>}
    <div className="munshi-toast-stack" aria-live="polite" aria-atomic="false">
      {notifications.map(item => <div key={item.id} className={`munshi-toast ${item.kind}`} role={item.kind === 'error' ? 'alert' : 'status'}>{item.message}</div>)}
    </div>
  </DialogContext.Provider>
}
