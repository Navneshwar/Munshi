import { useEffect, useRef, useState } from 'react'
import { cancel, confirm, getBills, getCustomers, getItems, getSuppliers, interpret, undoRequest, type Reply } from '../api'
import { createSpeechRecognition, speechRecognitionSupported } from '../voice/stt'
import { speak, stopSpeaking } from '../voice/tts'

type Turn = { transcript: string; reply: Reply | null }
export default function Talk({ active = true }: { active?: boolean }) {
  const [transcript, setTranscript] = useState('')
  const [interim, setInterim] = useState('')
  const [history, setHistory] = useState<Turn[]>([])
  const [reply, setReply] = useState<Reply | null>(null)
  const [recording, setRecording] = useState(false)
  const [typing, setTyping] = useState(false)
  const [text, setText] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [speaking, setSpeaking] = useState(() => 'speechSynthesis' in window) // voice first: replies are spoken unless turned off
  const [speakingNow, setSpeakingNow] = useState(false)
  const [undoBusy, setUndoBusy] = useState(false)
  const [undoUntil, setUndoUntil] = useState(0)
  const [now, setNow] = useState(Date.now())
  const [editTranscript, setEditTranscript] = useState(false)
  const [speechFailures, setSpeechFailures] = useState(0)
  const busy = useRef(false)
  const recognition = useRef<ReturnType<typeof createSpeechRecognition> | null>(null)
  const confirmationKey = useRef<{ proposalId: number; key: string } | null>(null)
  const gesture = useRef({ startX: 0, startY: 0, locked: false, pointerDown: false })
  const [locked, setLocked] = useState(false)
  const [dragOffset, setDragOffset] = useState({ x: 0, y: 0 })

  useEffect(() => {
    if (!undoUntil) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [undoUntil])

  useEffect(() => () => {
    recognition.current?.cancel()
    stopSpeaking()
  }, [])

  useEffect(() => {
    if (active) return
    recognition.current?.cancel()
    setRecording(false)
    setLocked(false)
    gesture.current.locked = false; gesture.current.pointerDown = false
    setDragOffset({ x: 0, y: 0 })
    stopSpeaking()
    setSpeakingNow(false)
  }, [active])

  function showSpeechResult(result: { text: string; alternatives?: string[]; error?: string }) {
    setRecording(false)
    setLocked(false)
    gesture.current.locked = false; gesture.current.pointerDown = false
    setDragOffset({ x: 0, y: 0 })
    setInterim('')
    if (result.error) {
      const failures = speechFailures + 1
      setSpeechFailures(failures)
      setError(result.error)
      if (failures >= 2) setTyping(true)
      return
    }
    setSpeechFailures(0)
    void submit(result.text, result.alternatives)
  }

  function startListening() {
    if (recording || loading) return
    setError('')
    recognition.current?.cancel()
    const speech = createSpeechRecognition(showSpeechResult, setInterim)
    recognition.current = speech
    if (!speech.supported) { setError('Speech recognition is not supported in this browser. Use Type instead.'); setTyping(true); return }
    setRecording(true)
    speech.start()
  }

  function cancelRecording(message: string) {
    recognition.current?.cancel()
    gesture.current.locked = false
    gesture.current.pointerDown = false
    setRecording(false); setLocked(false); setInterim(''); setDragOffset({ x: 0, y: 0 }); setError(message)
  }

  function sayReply(tamil: string, english: string) {
    setSpeakingNow(true)
    void speak(tamil, english).catch(reason => setError(reason instanceof Error ? reason.message : 'Could not play the spoken reply.')).finally(() => setSpeakingNow(false))
  }

  function stopReply() {
    stopSpeaking()
    setSpeakingNow(false)
  }

  function startUndoWindow() {
    const createdAt = Date.now()
    setNow(createdAt)
    setUndoUntil(createdAt + 10000)
  }

  function toggleAutoSpeech() {
    if (speaking) {
      stopReply()
      setSpeaking(false)
    } else {
      setSpeaking(true)
    }
  }

  async function submit(value: string, alternatives?: string[]) {
    const clean = value.trim()
    if (!clean) { setError('Please enter or say something first. Nothing was sent.'); return }
    if (busy.current) return
    if (transcript) setHistory(current => [...current, { transcript, reply }])
    busy.current = true; setTranscript(clean); setReply(null); setError(''); setLoading(true)
    try {
      const result = alternatives?.length ? await interpret(clean, undefined, alternatives) : await interpret(clean)
      if (result.heard) setTranscript(result.heard) // Chrome's guess that fit the shop; also re-sent after "Edhu?"
      setReply(result)
      if (result.saved_request_id) startUndoWindow()
      if (speaking && !result.proposal && !result.candidates) sayReply(result.reply_ta, result.reply_en)
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not reach Munshi. Check your connection and try again.') }
    finally { busy.current = false; setLoading(false) }
  }

  async function runAction(action: 'confirm' | 'cancel') {
    if (!reply?.proposal || busy.current) return
    busy.current = true
    const proposal = reply.proposal
    setLoading(true); setError('')
    try {
      if (!confirmationKey.current || confirmationKey.current.proposalId !== proposal.id) confirmationKey.current = { proposalId: proposal.id, key: crypto.randomUUID() }
      const result = action === 'confirm' ? await confirm(proposal.id, confirmationKey.current.key) : await cancel(proposal.id)
      if (action === 'confirm') confirmationKey.current = null
      setReply(result)
      if (action === 'confirm' && proposal.type === 'add_item') await getItems().catch(() => undefined)
      if (action === 'confirm' && proposal.type === 'add_contact') await (proposal.kind === 'supplier' ? getSuppliers() : getCustomers()).catch(() => undefined)
      if (action === 'confirm' && proposal.type === 'bill') await Promise.all([getBills(), getItems()]).catch(() => undefined)
      if (speaking) sayReply(result.reply_ta, result.reply_en)
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not complete that action. Please try again.') }
    finally { busy.current = false; setLoading(false) }
  }

  return <section className="talk-screen">
    <div className="conversation" aria-live="polite">
      <p className="eyebrow">TALK TO MUNSHI</p>
      {history.map((turn, index) => <div className="history-turn" key={`${index}-${turn.transcript}`}><div className="transcript"><span>You said</span><p>{turn.transcript}</p></div>{turn.reply && <article className="reply-card"><span className="card-label">MUNSHI SAYS</span><p className="tanglish">{turn.reply.reply_ta}</p><p className="translation">{turn.reply.reply_en}</p></article>}</div>)}
      {transcript ? <div className="transcript"><span>You said</span>{editTranscript ? <form onSubmit={event => { event.preventDefault(); setEditTranscript(false); void submit(text) }}><input aria-label="Edit transcript" value={text} onChange={event => setText(event.target.value)} /><button disabled={loading}>Send</button></form> : <p>{transcript}</p>}<button className="inline-action" onClick={() => { setText(transcript); setEditTranscript(value => !value) }}>Edit</button></div> : <div className="welcome"><div className="welcome-mark">வ</div><h2>Vanakkam!</h2><p>Tell me what happened at your shop.</p><p className="examples">“Anchor bolt evlo irukku?”</p></div>}
      {recording && interim && <p className="interim-transcript" aria-live="polite">Listening: {interim}</p>}
      {loading && <div className="status-card"><span className="spinner" />Sending to Munshi…</div>}
      {error && <div className="error-card" role="alert">{error}</div>}
      {reply && <>
        <article className="reply-card"><span className="card-label">MUNSHI SAYS</span><p className="tanglish">{reply.reply_ta}</p><p className="translation">{reply.reply_en}</p><div className="reply-tools"><button aria-pressed={speaking} onClick={toggleAutoSpeech}>{speaking ? 'Voice on' : 'Voice off'}</button><button onClick={() => speakingNow ? stopReply() : sayReply(reply.reply_ta, reply.reply_en)}>{speakingNow ? 'Stop speaking' : 'Speak reply'}</button></div></article>
        {reply.saved_request_id && <article className="confirm-card"><p>Request saved</p>{now < undoUntil && <button className="small-action" disabled={undoBusy || loading} onClick={async () => { setUndoBusy(true); try { await undoRequest(reply.saved_request_id!); setReply({ reply_ta: 'Seri, vittudren.', reply_en: 'Request undone.' }); setUndoUntil(0) } catch (e) { setError(e instanceof Error ? e.message : 'Could not undo this request.') } finally { setUndoBusy(false) } }}>Undo ({Math.max(0, Math.ceil((undoUntil - now) / 1000))}s)</button>}</article>}
        {reply.proposal && <article className="confirm-card"><p>{proposalSummary(reply.proposal)}</p>{reply.proposal.type === 'move' && <p className="confirm-route">{reply.proposal.from} → {reply.proposal.to}</p>}<div className="actions"><button disabled={loading} onClick={() => void runAction('confirm')}>Confirm</button><button className="secondary" disabled={loading} onClick={() => { setTyping(true); setText(transcript) }}>Change</button><button className="cancel" disabled={loading} onClick={() => void runAction('cancel')}>Cancel</button></div></article>}
        {reply.candidates?.map(candidate => <button className="candidate" key={candidate.item_id} disabled={loading} onClick={() => void chooseCandidate(candidate.item_id)}>{candidate.label}</button>)}
      </>}
    </div>
    {typing && <form className="type-form" onSubmit={event => { event.preventDefault(); void submit(text); setText(''); setTyping(false) }}><label htmlFor="typed-message">Type what happened</label><div><input id="typed-message" autoFocus value={text} onChange={event => setText(event.target.value)} placeholder="e.g. 5 box anchor bolt move" /><button type="submit" disabled={loading || !text.trim()}>Send</button></div></form>}
    <div className="talk-controls"><button className={`mic-button ${recording ? 'recording' : ''}`} aria-label={recording && locked ? 'Recording locked' : 'Drag microphone to centre'} aria-pressed={recording} disabled={loading} style={{ transform: `translate(${dragOffset.x}px, ${dragOffset.y}px)`, touchAction: 'none', zIndex: recording ? 3 : undefined }} onPointerDown={event => { event.preventDefault(); gesture.current = { startX: event.clientX, startY: event.clientY, locked: false, pointerDown: true }; event.currentTarget.setPointerCapture(event.pointerId); setDragOffset({ x: 0, y: 0 }); setError('') }} onPointerMove={event => { if (!gesture.current.pointerDown) return; const dx = event.clientX - gesture.current.startX; if (!gesture.current.locked) setDragOffset({ x: dx, y: gesture.current.startY - event.clientY }); if (dx > 80) { cancelRecording('Recording cancelled. Nothing was sent.'); return } if (!gesture.current.locked && event.clientY <= window.innerHeight / 2) { if (!speechRecognitionSupported()) { startListening(); gesture.current.locked = true; gesture.current.pointerDown = false; setDragOffset({ x: 0, y: 0 }); return } startListening(); gesture.current.locked = true; setLocked(true) } }} onPointerUp={event => { gesture.current.pointerDown = false; if (gesture.current.locked) return; setDragOffset({ x: 0, y: 0 }); setError(event.pointerType === 'touch' ? 'Recording discarded. Drag the microphone to the centre to start.' : 'Drag the microphone to the centre to start a voice command.') }} onPointerCancel={() => cancelRecording('Recording cancelled. Nothing was sent.')} onKeyDown={event => { if ((event.key === ' ' || event.key === 'Enter') && !event.repeat) { event.preventDefault(); startListening() } }} onKeyUp={event => { if (event.key === ' ' || event.key === 'Enter') recognition.current?.stop() }}><MicIcon /></button><p>{recording ? locked ? 'Recording locked · tap Stop when ready' : 'Listening…' : 'Drag microphone to centre'}</p>{recording && locked && <button className="small-action" onClick={() => { setLocked(false); gesture.current.locked = false; gesture.current.pointerDown = false; setDragOffset({ x: 0, y: 0 }); recognition.current?.stop() }}>Stop recording</button>}<button className="type-link" onClick={() => setTyping(value => !value)}>{typing ? 'Close typing' : 'Type instead'}</button></div>
  </section>

  async function chooseCandidate(itemId: number) {
    if (busy.current) return
    busy.current = true
    setLoading(true); setError('')
    try {
      const result = await interpret(transcript, itemId)
      setReply(result)
      if (result.saved_request_id) startUndoWindow()
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not reach Munshi. Check your connection and try again.') }
    finally { busy.current = false; setLoading(false) }
  }
}

function MicIcon() { return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none"><rect x="9" y="3" width="6" height="12" rx="3" stroke="currentColor" strokeWidth="2"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3m-4 0h8" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/></svg> }
function proposalSummary(proposal: NonNullable<Reply['proposal']>) {
  if (proposal.type === 'move') return `Move ${proposal.qty} ${proposal.unit} ${proposal.item_label}`
  if (proposal.type === 'bill') return `Complete bill: ${proposal.qty} ${proposal.unit} ${proposal.item_label} · ₹${proposal.amount_inr}`
  if (proposal.type === 'add_item') return `Add ${proposal.item_label} with unknown price and zero stock`
  return `Add ${proposal.kind ?? 'contact'} ${proposal.name ?? ''}`
}
