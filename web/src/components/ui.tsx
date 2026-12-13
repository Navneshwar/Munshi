import { useEffect, useId, useRef, useState, type ReactNode } from 'react'

// Shared look from the "Refine Dashboard Billing" design (Munshi-team-contract).
export const screen = 'min-h-0 flex-1 overflow-y-auto bg-canvas px-4 pt-6 pb-10 text-ink sm:px-6 xl:px-7'
export const card = 'min-w-0 rounded-lg border border-line bg-white shadow-[0_1px_2px_#1d362008]'
export const input = 'min-h-11 min-w-0 rounded-lg border border-line bg-white px-3 text-sm text-ink placeholder:text-muted'
export const button = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border border-line bg-white px-4 text-sm font-semibold text-ink hover:bg-canvas disabled:opacity-50'
export const primary = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-pine px-4 text-sm font-semibold text-white hover:bg-[var(--color-brand-dark)] disabled:opacity-50'
export const textLink = 'inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-pine hover:underline'

export const money = (value: number) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: Number.isInteger(value) ? 0 : 2 }).format(value)

const paths: Record<string, string> = {
  trend: 'm3 17 6-6 4 4 7-8m-5 0h5v5',
  bag: 'M5 7h14l2 14H3L5 7zm4 2V6a3 3 0 1 1 6 0v3',
  users: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m7-10a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm13 10v-2a4 4 0 0 0-3-3.9M16 3a4 4 0 0 1 0 8',
  bell: 'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-8 12a2 2 0 0 0 4 0',
  layers: 'm12 3 9 5-9 5-9-5 9-5zm-9 9 9 5 9-5M3 16l9 5 9-5',
  box: 'm12 3 9 4.5v9L12 21l-9-4.5v-9L12 3zm0 9 9-4.5M12 12 3 7.5m9 4.5v9M7.5 5.3l9 4.5',
  truck: 'M2 5h13v12H2zM15 9h4l3 4v4h-7M9 17a2 2 0 1 1-4 0m15 0a2 2 0 1 1-4 0',
  receipt: 'M5 3l2 2 2-2 3 2 3-2 2 2 2-2v18l-2-2-2 2-3-2-3 2-2-2-2 2V3zm4 6h6m-6 4h6m-6 4h3',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zm5-2 5 5',
  chevron: 'm9 18 6-6-6-6',
  calendar: 'M4 5h16v16H4zM8 3v4m8-4v4M4 10h16',
  plus: 'M12 5v14M5 12h14',
  arrow: 'M4 12h15m-6-6 6 6-6 6',
  alert: 'M12 3 2.5 20h19L12 3zm0 6v5m0 3h.01',
  clock: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zm0-15v5l3 2',
  check: 'm5 12 4 4L19 6',
  x: 'm6 6 12 12M18 6 6 18',
  trash: 'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
  download: 'M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4',
  upload: 'M12 21V9m-5 5 5-5 5 5M4 7V3h16v4',
  help: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zm-2.5-13a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14m0 3h.01',
  'file-spreadsheet': 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 12h8M8 16h8M12 12v8',
}

export function Icon({ name, size = 18, className }: { name: string; size?: number; className?: string }) {
  return <svg aria-hidden="true" className={className} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name] ?? paths.box} /></svg>
}

export function Badge({ children, tone = 'green' }: { children: ReactNode; tone?: 'green' | 'amber' | 'neutral' }) {
  return <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap ${tone === 'amber' ? 'bg-[#fbf0da] text-[#785017]' : tone === 'neutral' ? 'bg-[#eef1ef] text-[#46574c]' : 'bg-mint text-pine'}`}>{children}</span>
}

export function CardHeader({ title, icon, action }: { title: string; icon?: string; action?: ReactNode }) {
  return <div className="flex min-h-[61px] flex-wrap items-center justify-between gap-x-3 border-b border-line px-5 py-2">
    <h2 className="m-0 flex items-center gap-2.5 text-[16px] font-bold tracking-[-.2px]">{icon && <Icon name={icon} className={icon === 'alert' ? 'text-[#90601b]' : 'text-pine'} />}{title}</h2>{action}
  </div>
}

export function Modal({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    const previousFocus = document.activeElement
    // jsdom has no showModal; the open attribute keeps the content visible in tests.
    if (dialog?.showModal) dialog.showModal(); else dialog?.setAttribute('open', '')
    return () => { dialog?.close?.(); if (previousFocus instanceof HTMLElement && previousFocus.isConnected) previousFocus.focus() }
  }, [])
  return <dialog ref={ref} aria-labelledby="modal-title" onCancel={e => { e.preventDefault(); onClose() }} className="m-auto max-h-[90dvh] w-[min(640px,calc(100%-2rem))] overflow-auto rounded-2xl border border-line bg-white p-0 text-ink shadow-xl backdrop:bg-[#172b21]/45">
    <div className="flex items-center justify-between gap-4 border-b border-line px-5 py-3"><h2 id="modal-title" className="m-0 text-lg font-bold">{title}</h2><button aria-label="Close dialog" onClick={onClose} className="grid size-11 place-items-center rounded-lg border-0 bg-transparent text-muted hover:bg-canvas"><Icon name="x" /></button></div>
    {children}
  </dialog>
}

// A small "i": hover with a mouse, or tap on a phone, to read what something means.
export function InfoTip({ text }: { text: string }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  return <span className="info-tip-wrap">
    <button type="button" className="info-tip" aria-label="What is this?" aria-describedby={id} aria-expanded={open}
      onClick={event => { event.preventDefault(); event.stopPropagation(); setOpen(!open) }} onBlur={() => setOpen(false)}>i</button>
    <span id={id} role="tooltip" className={open ? 'info-tip-text open' : 'info-tip-text'}>{text}</span>
  </span>
}
