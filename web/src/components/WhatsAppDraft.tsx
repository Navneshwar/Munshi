import { useState } from 'react'

export default function WhatsAppDraft({ phone, message, label = 'Send on WhatsApp' }: { phone: string | null | undefined; message: string; label?: string }) {
  const [opened, setOpened] = useState(false)
  const [sent, setSent] = useState(false)
  const number = phone?.replace(/\D/g, '')
  if (!number) return <span className="settings-description">Add a WhatsApp number to message this contact.</span>
  const href = `https://wa.me/${number}?text=${encodeURIComponent(message)}`
  return <details className="contact-whatsapp-draft">
    <summary>Draft WhatsApp message</summary>
    <pre className="whatsapp-message-preview">{message}</pre>
    <div className="row-actions"><a className="row-action-link" href={href} target="_blank" rel="noreferrer" onClick={() => setOpened(true)}>{label}</a><button type="button" className="small-action" disabled={!opened || sent} onClick={() => setSent(true)}>{sent ? 'Marked sent' : 'I sent it'}</button></div>
  </details>
}
