import { useEffect, useRef, useState } from 'react'
import { cancel, confirm, getBills, getCustomers, getItems, getSuppliers, interpret, transcribeAudio, undoRequest, type RecordId, type Reply } from '../api'
import { createAudioTranscription, createSpeechRecognition } from '../voice/stt'
import { speak, stopSpeaking } from '../voice/tts'

type Turn = { transcript: string; reply: Reply | null }
type PendingTurn = { text: string; alternatives?: string[]; itemId?: RecordId; key: string }
export default function Talk({ active = true, recordingRequest = 0 }: { active?: boolean; recordingRequest?: number }) {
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
  const [stopping, setStopping] = useState(false)
  const [serverRecording, setServerRecording] = useState(false)
  const serverRecordingRef = useRef(false)
  const busy = useRef(false)
  const recognition = useRef<ReturnType<typeof createSpeechRecognition> | null>(null)
  const confirmationKey = useRef<{ proposalId: RecordId; key: string } | null>(null)
  const retryTurn = useRef<PendingTurn | null>(null)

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
    setStopping(false)
    setServerRecording(false)
    serverRecordingRef.current = false
    stopSpeaking()
    setSpeakingNow(false)
  }, [active])

  function showSpeechResult(result: { text: string; alternatives?: string[]; error?: string }) {
    const usedServerAsr = serverRecordingRef.current
    setRecording(false)
    setStopping(false)
    setServerRecording(false)
    serverRecordingRef.current = false
    setInterim('')
    if (result.error) {
      setError(result.error)
      if (usedServerAsr) setTyping(true)
      return
    }
    void submit(result.text, result.alternatives)
  }

  function startListening() {
    if (recording || loading) return
    setError('')
    setInterim('')
    setStopping(false)
    setServerRecording(false)
    serverRecordingRef.current = false
    recognition.current?.cancel()
    let speech = createSpeechRecognition(showSpeechResult, setInterim)
    if (!speech.supported) {
      speech = createAudioTranscription(showSpeechResult, transcribeAudio)
      setServerRecording(speech.supported)
      serverRecordingRef.current = speech.supported
    }
    recognition.current = speech
    if (!speech.supported) { setError('Speech recognition is not supported here. Use Type instead.'); setTyping(true); return }
    setRecording(true)
    speech.start()
  }

  useEffect(() => {
    if (active && recordingRequest > 0) startListening()
  }, [active, recordingRequest])

  function stopListening() {
    if (!recording || stopping) return
    setStopping(true)
    recognition.current?.stop()
  }

  function cancelRecording(message: string) {
    recognition.current?.cancel()
    setRecording(false); setStopping(false); setInterim(''); setError(message)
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

  async function submit(value: string, alternatives?: string[], itemId?: RecordId, retryKey?: string) {
    const clean = value.trim()
    if (!clean) { setError('Please enter or say something first. Nothing was sent.'); return }
    if (busy.current) return
    if (!retryKey && transcript) setHistory(current => [...current, { transcript, reply }])
    const key = retryKey ?? crypto.randomUUID()
    retryTurn.current = { text: clean, alternatives, itemId, key }
    busy.current = true; setTranscript(clean); setReply(null); setError(''); setLoading(true)
    try {
      const result = await interpret(clean, itemId, alternatives, key)
      retryTurn.current = null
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
      if (!confirmationKey.current || String(confirmationKey.current.proposalId) !== String(proposal.id)) confirmationKey.current = { proposalId: proposal.id, key: crypto.randomUUID() }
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
      {history.map((turn, index) => <div className="history-turn" key={`${index}-${turn.transcript}`}><div className="transcript chat-message user-message"><span>You said</span><p>{turn.transcript}</p></div>{turn.reply && <article className="reply-card chat-message munshi-message"><span className="card-label">MUNSHI SAYS</span><p className="tanglish">{turn.reply.reply_ta}</p><p className="translation">{turn.reply.reply_en}</p></article>}</div>)}
      {transcript ? <div className="transcript chat-message user-message"><span>You said</span>{editTranscript ? <form onSubmit={event => { event.preventDefault(); setEditTranscript(false); void submit(text) }}><input aria-label="Edit transcript" value={text} onChange={event => setText(event.target.value)} /><button disabled={loading}>Send</button></form> : <p>{transcript}</p>}<button className="inline-action" onClick={() => { setText(transcript); setEditTranscript(value => !value) }}>Edit</button></div> : <div className="welcome"><div className="welcome-mark">வ</div><h2>Vanakkam!</h2><p>Tell me what happened at your shop.</p><p className="examples">“Anchor bolt evlo irukku?”</p></div>}
      {recording && interim && <p className="interim-transcript" aria-live="polite">Listening: {interim}</p>}
      {loading && <div className="status-card"><span className="spinner" />Sending to Munshi…</div>}
      {error && <div className="error-card" role="alert">{error}{retryTurn.current && <button className="small-action" disabled={loading} onClick={() => { const turn = retryTurn.current; if (turn) void submit(turn.text, turn.alternatives, turn.itemId, turn.key) }}>Retry</button>}</div>}
      {reply && <>
        <article className="reply-card chat-message munshi-message"><span className="card-label">MUNSHI SAYS</span><p className="tanglish">{reply.reply_ta}</p><p className="translation">{reply.reply_en}</p><div className="reply-tools"><button aria-pressed={speaking} onClick={toggleAutoSpeech}>{speaking ? 'Voice on' : 'Voice off'}</button><button onClick={() => speakingNow ? stopReply() : sayReply(reply.reply_ta, reply.reply_en)}>{speakingNow ? 'Stop speaking' : 'Speak reply'}</button></div>{reply.wa_link && <a className="primary-action" href={reply.wa_link} target="_blank" rel="noreferrer">Open WhatsApp</a>}</article>
        {reply.saved_request_id && <article className="confirm-card"><p>Request saved</p>{now < undoUntil && <button className="small-action" disabled={undoBusy || loading} onClick={async () => { setUndoBusy(true); try { await undoRequest(reply.saved_request_id!); setReply({ reply_ta: 'Seri, vittudren.', reply_en: 'Request undone.' }); setUndoUntil(0) } catch (e) { setError(e instanceof Error ? e.message : 'Could not undo this request.') } finally { setUndoBusy(false) } }}>Undo ({Math.max(0, Math.ceil((undoUntil - now) / 1000))}s)</button>}</article>}
        {reply.proposal && <article className="confirm-card"><p>{proposalSummary(reply.proposal)}</p>{reply.proposal.type === 'move' && <p className="confirm-route">{reply.proposal.from} → {reply.proposal.to}</p>}<div className="actions"><button disabled={loading} onClick={() => void runAction('confirm')}>Confirm</button><button className="secondary" disabled={loading} onClick={() => { setTyping(true); setText(transcript) }}>Change</button><button className="cancel" disabled={loading} onClick={() => void runAction('cancel')}>Cancel</button></div></article>}
        {reply.candidates?.map(candidate => <button className="candidate" key={candidate.item_id} disabled={loading} onClick={() => void chooseCandidate(candidate.item_id)}>{candidate.label}</button>)}
      </>}
    </div>
    {typing && <form className="type-form" onSubmit={event => { event.preventDefault(); void submit(text); setText(''); setTyping(false) }}><label htmlFor="typed-message">Type what happened</label><div><input id="typed-message" autoFocus value={text} onChange={event => setText(event.target.value)} placeholder="e.g. 5 box anchor bolt move" /><button type="submit" disabled={loading || !text.trim()}>Send</button></div></form>}
    <div className="talk-controls"><div className="talk-recording-actions"><button className={`mic-button ${recording ? 'recording' : ''}`} aria-label={recording ? (stopping ? 'Finishing recording' : 'Stop recording') : 'Start recording'} aria-pressed={recording} disabled={loading || stopping} onClick={recording ? stopListening : startListening}><MicIcon /></button>{recording && <button className="cancel-recording" onClick={() => { setServerRecording(false); serverRecordingRef.current = false; cancelRecording('Recording cancelled. Nothing was sent.') }}>Cancel</button>}</div><p>{recording ? stopping ? 'Finishing your recording…' : serverRecording ? 'Recording · audio will be transcribed by the server' : 'Recording · click the microphone to stop' : 'Tap the microphone to speak'}</p><button className="type-link" onClick={() => { if (recording) { recognition.current?.cancel(); setRecording(false); setStopping(false); setServerRecording(false); serverRecordingRef.current = false }; setTyping(value => !value) }}>{typing ? 'Close typing' : 'Type instead'}</button></div>
  </section>

  async function chooseCandidate(itemId: RecordId) {
    if (busy.current) return
    busy.current = true
    const key = crypto.randomUUID()
    retryTurn.current = { text: transcript, itemId, key }
    setLoading(true); setError('')
    try {
      const result = await interpret(transcript, itemId, undefined, key)
      retryTurn.current = null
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
  if (proposal.type === 'shortage') return `Record a showcase shortage for ${proposal.item_label ?? 'this product'}`
  if (proposal.type === 'bill') return `Complete bill: ${proposal.qty} ${proposal.unit} ${proposal.item_label} · ₹${proposal.amount_inr}`
  if (proposal.type === 'add_item') return `Add ${proposal.item_label} with unknown price and zero stock`
  if (proposal.type === 'add_contact') return `Add ${proposal.kind ?? 'contact'} ${proposal.name ?? ''}`
  return 'Confirm this operation'
}
