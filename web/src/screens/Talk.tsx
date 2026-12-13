import { useEffect, useRef, useState } from 'react'
import { cancel, confirm, getBills, getCustomerCredit, getCustomers, getHealth, getItems, getPayments, getPurchases, getSuppliers, downloadExport, askMunshi, interpret, transcribeAudio, undoRequest, type RecordId, type Reply } from '../api'
import { createAudioTranscription, createSpeechRecognition, type SpeechResult } from '../voice/stt'
import { createAudioLevelMonitor } from '../voice/level'
import { speak, stopSpeaking, useServerVoice } from '../voice/tts'
import { DotList } from '../components/charts'
import { navigationTarget, type NavigationTarget } from '../voice/navigation'

// Examples only fill the type box; the owner still presses Send.
const EXAMPLES = [
  { title: 'Switch screens', sentences: ['Open billing', 'Show inventory', 'Go to dashboard'] },
  { title: 'At the counter', sentences: ['Anchor bolt 10 mm illa', '5 box anchor bolt godown-la irundhu showcase-ku'] },
  { title: 'About your shop', sentences: ['Last week evlo vithom?', 'Innaiku enna order pannanum?'] },
]

// Same words as replies.did_not_hear() in api/app/replies.py.
const UNCLEAR_TA = 'Sariya kekkala, innoru thadava sollunga.'
const UNCLEAR_EN = "I didn't hear clearly, please say it again."
const STOP_WORDS = /^(pothum|podhum|stop|niruthu|nirutthu|bye)\b/i

type Turn = { transcript: string; reply: Reply | null }
type PendingTurn = { text: string; alternatives?: string[]; itemId?: RecordId; key: string }
export default function Talk({ active = true, recordingRequest = 0, cancelRecordingRequest = 0, onChanged, onNavigate }: { active?: boolean; recordingRequest?: number; cancelRecordingRequest?: number; onChanged?: () => void; onNavigate?: (target: NavigationTarget) => void }) {
  const askSession = useRef<string | undefined>(undefined)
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
  const conversationRef = useRef<HTMLDivElement>(null)
  const [stopping, setStopping] = useState(false)
  const [whatsappOpenedLink, setWhatsappOpenedLink] = useState<string | null>(null)
  const [whatsappSentLink, setWhatsappSentLink] = useState<string | null>(null)
  const serverSttAvailableRef = useRef(false)
  const [audioLevel, setAudioLevel] = useState(0)
  const busy = useRef(false)
  const recognition = useRef<ReturnType<typeof createSpeechRecognition> | null>(null)
  const levelMonitor = useRef<ReturnType<typeof createAudioLevelMonitor> | null>(null)
  const confirmationKey = useRef<{ proposalId: RecordId; key: string } | null>(null)
  const retryTurn = useRef<PendingTurn | null>(null)
  const voiceFailures = useRef(0) // failed recordings in a row; typed input opens after 2
  const awaitingAnswer = useRef(false) // Munshi asked something back, so a one-word answer ("sari", "8mm") is fine
  const [notice, setNotice] = useState('')
  // Hands-free: stop on ~1.2 s of silence, send, speak the reply, then listen again.
  const [handsFree, setHandsFree] = useState(false)
  const handsFreeRef = useRef(false)
  const vad = useRef({ startedAt: 0, lastSound: 0, floor: 0, spoke: false, done: true, timer: 0 })
  const [resume, setResume] = useState(0) // bumped to listen again once the reply is done
  useEffect(() => { awaitingAnswer.current = Boolean(reply?.proposal || reply?.candidates?.length) }, [reply])

  useEffect(() => {
    if (!undoUntil) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [undoUntil])

  useEffect(() => () => {
    recognition.current?.cancel()
    levelMonitor.current?.stop()
    stopSpeaking()
  }, [])

  useEffect(() => {
    let mounted = true
    void getHealth().then(health => {
      if (mounted) {
        const available = health.keys.voice_stt_ready === true
        serverSttAvailableRef.current = available
        useServerVoice(health.keys.voice_tts_ready === true)
      }
    }).catch(() => { if (mounted) serverSttAvailableRef.current = false })
    return () => { mounted = false }
  }, [])

  useEffect(() => {
    if (active) return
    recognition.current?.cancel()
    levelMonitor.current?.stop()
    levelMonitor.current = null
    setAudioLevel(0)
    setRecording(false)
    setStopping(false)
    stopSpeaking()
    setSpeakingNow(false)
  }, [active])

  function showSpeechResult(result: SpeechResult) {
    levelMonitor.current?.stop()
    levelMonitor.current = null
    setAudioLevel(0)
    setRecording(false)
    setStopping(false)
    setInterim('')
    // CLAUDE.md: under 1 second, nothing heard, or under 2 words is "Sariya kekkala"; save nothing.
    endTurnTimer()
    if (handsFreeRef.current && !result.error && STOP_WORDS.test(result.text.trim())) { exitHandsFree('Hands-free off.'); return }
    const tooShort = !result.error && result.text.trim().split(/\s+/).length < 2 && !awaitingAnswer.current
    if (result.error || tooShort) {
      // Only a real speech-service failure switches this session to browser speech; a short tap does not.
      if (result.reason === 'server') serverSttAvailableRef.current = false
      voiceFailures.current += 1
      const unclear = tooShort || result.reason === 'unclear'
      setError(unclear ? `${UNCLEAR_TA} (${UNCLEAR_EN})` : result.reason === 'server' ? `${result.error} Tap the microphone again to try browser speech.` : result.error ?? UNCLEAR_EN)
      const said = unclear && speaking ? sayReply(UNCLEAR_TA, UNCLEAR_EN) : Promise.resolve()
      if (voiceFailures.current >= 2 || result.reason === 'mic') { setTyping(true); exitHandsFree() }
      else if (handsFreeRef.current) void said.then(listenAgain)
      return
    }
    voiceFailures.current = 0
    if (result.cutOff) setNotice('Recording stopped at the 100-second limit. What you said until then was sent; say the rest again if it is missing.')
    void submit(result.text, result.alternatives)
  }

  function startListening() {
    if (recording || loading) return
    setError('')
    setNotice('')
    setInterim('')
    setStopping(false)
    recognition.current?.cancel()
    levelMonitor.current?.stop()
    levelMonitor.current = null
    const onLevel = (level: number) => { setAudioLevel(level); hearLevel(level) }
    const onInterim = (words: string) => { setInterim(words); if (words) hearSound() }
    const createServerSpeech = () => createAudioTranscription(showSpeechResult, transcribeAudio, onLevel)
    let usingServer = serverSttAvailableRef.current
    let speech = usingServer ? createServerSpeech() : createSpeechRecognition(showSpeechResult, onInterim)
    if (!speech.supported) {
      usingServer = !usingServer
      speech = usingServer ? createServerSpeech() : createSpeechRecognition(showSpeechResult, onInterim)
    }
    if (!speech.supported) {
      setError('Speech recognition is not supported here. Use Type instead.')
      setTyping(true)
      return
    }
    // Browser speech gets no separate level meter: a second open microphone makes Android Chrome's recognition fail.
    recognition.current = speech
    setRecording(true)
    speech.start()
    if (handsFreeRef.current) startTurnTimer()
  }
  // Listen again only after the screen has finished the last turn (not loading, not recording).
  useEffect(() => { if (resume && handsFreeRef.current && !loading && !recording) startListening() }, [resume, loading])

  function hearSound() { vad.current.lastSound = Date.now(); vad.current.spoke = true }
  function hearLevel(level: number) {
    const v = vad.current
    if (Date.now() - v.startedAt < 400) { v.floor = Math.max(v.floor, level); return } // room noise before speaking
    if (level > Math.max(0.12, v.floor * 1.5)) hearSound()
  }
  function startTurnTimer() {
    const v = vad.current
    window.clearInterval(v.timer)
    Object.assign(v, { startedAt: Date.now(), lastSound: 0, floor: 0, spoke: false, done: false })
    v.timer = window.setInterval(() => {
      const now = Date.now()
      if (v.done) return
      if (v.spoke && now - v.lastSound > 1200 || now - v.startedAt > 15000) { v.done = true; setStopping(true); recognition.current?.stop() }
      else if (!v.spoke && now - v.startedAt > 8000) { v.done = true; exitHandsFree('Hands-free off: nobody spoke.'); cancelRecording('') }
    }, 200)
  }
  function endTurnTimer() { vad.current.done = true; window.clearInterval(vad.current.timer) }
  function listenAgain() { if (handsFreeRef.current) setResume(n => n + 1) }
  function exitHandsFree(message = '') {
    handsFreeRef.current = false; setHandsFree(false); endTurnTimer()
    if (message) setNotice(message)
  }
  function toggleHandsFree() {
    if (handsFreeRef.current) { exitHandsFree(); if (recording) cancelRecording(''); return }
    handsFreeRef.current = true; setHandsFree(true)
    if (!recording) startListening()
  }

  useEffect(() => {
    if (!active || recordingRequest === 0) return
    if (recording) stopListening()
    else startListening()
  }, [active, recordingRequest])

  useEffect(() => {
    if (active && recording && cancelRecordingRequest > 0) cancelRecording('Recording cancelled. Nothing was sent.')
  }, [active, cancelRecordingRequest])

  function stopListening() {
    if (!recording || stopping) return
    setStopping(true)
    levelMonitor.current?.stop()
    levelMonitor.current = null
    recognition.current?.stop()
  }

  function cancelRecording(message: string) {
    endTurnTimer()
    if (message) exitHandsFree()
    recognition.current?.cancel()
    levelMonitor.current?.stop()
    levelMonitor.current = null
    setAudioLevel(0)
    setRecording(false); setStopping(false); setInterim(''); setError(message)
  }

  function sayReply(tamil: string, english: string): Promise<void> {
    setSpeakingNow(true)
    return speak(tamil, english).catch(reason => setError(reason instanceof Error ? reason.message : 'Could not play the spoken reply.')).finally(() => setSpeakingNow(false))
  }
  // Speak the reply (if on), then listen again in hands-free mode.
  function replyAndContinue(tamil: string, english: string) {
    const said = speaking ? sayReply(tamil, english) : Promise.resolve()
    if (handsFreeRef.current) void said.then(listenAgain)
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

  // Keep the newest message in view as the conversation grows.
  useEffect(() => {
    const el = conversationRef.current
    if (!transcript && !history.length && !reply && !loading && !error) return // the welcome screen starts at its top
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    el?.scrollTo?.({ top: el.scrollHeight, behavior: reduced ? 'auto' : 'smooth' })
  }, [history.length, transcript, reply, loading, error])

  // One way to fix what was heard: edit the sentence in place and send it again.
  function startEdit() { setText(transcript); setEditTranscript(true) }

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
    const destination = navigationTarget(clean)
    if (destination && onNavigate) {
      if (reply?.proposal) { setError('Confirm or cancel the pending action before switching screens.'); return }
      exitHandsFree()
      stopReply()
      retryTurn.current = null
      setError(''); setNotice(''); setTranscript(clean)
      setReply({ reply_ta: '', reply_en: `Opened ${destination === 'Home' ? 'Dashboard' : destination}.` })
      onNavigate(destination)
      return
    }
    if (!retryKey && transcript) setHistory(current => [...current, { transcript, reply }])
    const key = retryKey ?? crypto.randomUUID()
    retryTurn.current = { text: clean, alternatives, itemId, key }
    busy.current = true; setTranscript(clean); setReply(null); setError(''); setLoading(true)
    try {
      // One input: the counter rules answer first; report questions ('ask_business') and anything the
      // rules do not understand go to Ask Munshi. If Ask Munshi cannot answer, the counter reply stands.
      let result = await interpret(clean, itemId, alternatives, key)
      if ((result.intent === 'unknown' || result.intent === 'ask_business' || result.not_understood) && !result.proposal && !result.candidates && !itemId) {
        const counterReply = result
        result = await askMunshi(clean, askSession.current).catch(() => counterReply)
      }
      if ('session_id' in result) askSession.current = String(result.session_id)
      retryTurn.current = null
      if (result.heard) setTranscript(result.heard) // Chrome's guess that fit the shop; also re-sent after "Edhu?"
      setReply(result)
      if (result.saved_request_id) onChanged?.()
      if (result.saved_request_id) startUndoWindow()
      replyAndContinue(result.reply_ta, result.reply_en) // read-backs and "Edhu?" are spoken too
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
      if (action === 'confirm') onChanged?.()
      if (action === 'confirm' && proposal.type === 'add_item') await getItems().catch(() => undefined)
      if (action === 'confirm' && proposal.type === 'add_contact') await (proposal.kind === 'supplier' ? getSuppliers() : getCustomers()).catch(() => undefined)
      if (action === 'confirm' && proposal.type === 'bill') await Promise.all([getBills(), getItems()]).catch(() => undefined)
      if (action === 'confirm' && proposal.type === 'purchase') await Promise.all([getPurchases(), getItems()]).catch(() => undefined)
      if (action === 'confirm' && proposal.type === 'payment') await getPayments().catch(() => undefined)
      if (action === 'confirm' && proposal.type === 'credit_policy' && proposal.customer_id) {
        await Promise.all([getCustomerCredit(proposal.customer_id), getCustomers()]).catch(() => undefined)
      }
      replyAndContinue(result.reply_ta, result.reply_en)
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not complete that action. Please try again.') }
    finally { busy.current = false; setLoading(false) }
  }

  return <section className="talk-screen">
    <div className="talk-toolbar">{'speechSynthesis' in window && <button type="button" role="switch" aria-checked={speaking} className="voice-switch" onClick={toggleAutoSpeech}><span className="voice-switch-track" aria-hidden="true"><i /></span>Spoken replies</button>}<button type="button" role="switch" aria-checked={handsFree} className="voice-switch" onClick={toggleHandsFree}><span className="voice-switch-track" aria-hidden="true"><i /></span>Hands-free</button></div>
    <div className="conversation" aria-live="polite" ref={conversationRef}>
      {history.map((turn, index) => <div className="history-turn" key={`${index}-${turn.transcript}`}><div className="transcript chat-message user-message"><span className="sr-only">You said</span><p>{turn.transcript}</p></div>{turn.reply && <article className="reply-card chat-message munshi-message"><span className="sr-only">Munshi says</span><p className="tanglish">{turn.reply.reply_ta}</p><p className="translation" style={{ whiteSpace: 'pre-line' }}>{turn.reply.reply_en}</p></article>}</div>)}
      {transcript ? <div className="transcript chat-message user-message"><span className="sr-only">You said</span>{editTranscript ? <form onSubmit={event => { event.preventDefault(); setEditTranscript(false); void submit(text) }}><input aria-label="Edit transcript" autoFocus value={text} onChange={event => setText(event.target.value)} /><button disabled={loading}>Send</button></form> : <p>{transcript}</p>}{(!reply?.proposal || editTranscript) && <button className="inline-action" onClick={() => editTranscript ? setEditTranscript(false) : startEdit()}>{editTranscript ? 'Cancel' : 'Edit'}</button>}</div> : <div className="welcome"><div className="welcome-mark">வ</div><h2>Vanakkam!</h2><p>Tell me what happened at the counter, or ask anything about your shop.</p><div className="example-groups">{EXAMPLES.map(group => <div className="example-group" key={group.title}><span>{group.title}</span><div className="example-chips">{group.sentences.map(sentence => <button key={sentence} type="button" className="example-chip" disabled={loading || recording} onClick={() => { setText(sentence); setTyping(true) }}>{sentence}</button>)}</div></div>)}</div><p className="example-note">Tap an example to put it in the type box. Nothing is sent until you press Send.</p></div>}
      {recording && interim && <p className="interim-transcript" aria-live="polite">Listening: {interim}</p>}
      {loading && <div className="status-card"><span className="spinner" />Sending to Munshi…</div>}
      {notice && <p className="status-card" role="status">{notice}</p>}
      {error && <div className="error-card" role="alert">{error}{retryTurn.current && <button className="small-action" disabled={loading} onClick={() => { const turn = retryTurn.current; if (turn) void submit(turn.text, turn.alternatives, turn.itemId, turn.key) }}>Retry</button>}</div>}
      {reply?.export_file && <button className="small-action" onClick={() => { const file = reply.export_file!; void downloadExport(file.module, file.format).catch(reason => setError(reason instanceof Error ? reason.message : 'Export failed.')) }}>Download {reply.export_file.format.toUpperCase()}</button>}
      {reply && <>
        <article className="reply-card chat-message munshi-message"><span className="sr-only">Munshi says</span><p className="tanglish">{reply.reply_ta}</p><p className="translation" style={{ whiteSpace: 'pre-line' }}>{reply.reply_en}</p>{reply.table && <ReplyTable table={reply.table} />}<div className="reply-tools"><button onClick={() => speakingNow ? stopReply() : sayReply(reply.reply_ta, reply.reply_en)}>{speakingNow ? 'Stop speaking' : 'Speak reply'}</button></div>{reply.wa_link && <><pre className="whatsapp-message-preview">{whatsappDraftText(reply.wa_link)}</pre><div className="row-actions"><a className="primary-action" href={reply.wa_link} target="_blank" rel="noreferrer" onClick={() => setWhatsappOpenedLink(reply.wa_link!)}>Send on WhatsApp</a><button className="small-action" disabled={whatsappOpenedLink !== reply.wa_link || whatsappSentLink === reply.wa_link} onClick={() => setWhatsappSentLink(reply.wa_link!)}>{whatsappSentLink === reply.wa_link ? 'Marked sent' : 'I sent it'}</button></div></>}</article>
        {reply.saved_request_id && <article className="confirm-card"><p>Request saved</p>{now < undoUntil && <button className="small-action" disabled={undoBusy || loading} onClick={async () => { setUndoBusy(true); try { await undoRequest(reply.saved_request_id!); setReply({ reply_ta: 'Seri, vittudren.', reply_en: 'Request undone.' }); setUndoUntil(0) } catch (e) { setError(e instanceof Error ? e.message : 'Could not undo this request.') } finally { setUndoBusy(false) } }}>Undo ({Math.max(0, Math.ceil((undoUntil - now) / 1000))}s)</button>}</article>}
        {reply.proposal && <article className="confirm-card"><p>{proposalSummary(reply.proposal)}</p>{reply.proposal.type === 'move' && <p className="confirm-route">{reply.proposal.from} → {reply.proposal.to}</p>}<div className="actions"><button disabled={loading} onClick={() => void runAction('confirm')}>Confirm</button><button className="secondary" disabled={loading} onClick={startEdit}>Change</button><button className="cancel" disabled={loading} onClick={() => void runAction('cancel')}>Cancel</button></div></article>}
        {reply.candidates?.map(candidate => <button className="candidate" key={candidate.item_id} disabled={loading} onClick={() => void chooseCandidate(candidate.item_id)}>{candidate.label}</button>)}
      </>}
    </div>
    {typing && <form className="type-form" onSubmit={event => { event.preventDefault(); void submit(text); setText(''); setTyping(false) }}><label htmlFor="typed-message">Type what happened</label><div><input id="typed-message" autoFocus value={text} onChange={event => setText(event.target.value)} placeholder="e.g. 5 box anchor bolt move" /><button type="submit" disabled={loading || !text.trim()}>Send</button></div></form>}
    <div className={`talk-controls ${typing ? 'typing' : ''}`}><div className="talk-recording-actions"><div className="mic-stage" style={{ '--level': audioLevel } as React.CSSProperties}>{recording && <span className="voice-orb" role="img" aria-label="Live microphone volume"><i /><i /><i /></span>}<button className={`mic-button ${recording ? 'recording' : ''}`} aria-label={recording ? (stopping ? 'Finishing recording' : 'Stop recording') : 'Start recording'} aria-pressed={recording} disabled={loading || stopping} onClick={recording ? stopListening : startListening}><MicIcon /></button></div>{recording && <button className="cancel-recording" onClick={() => cancelRecording('Recording cancelled. Nothing was sent.')}>Cancel</button>}</div><p>{recording ? stopping ? 'Finishing your recording…' : 'Listening… tap the microphone to stop' : 'Tap the microphone to speak'}</p><p className="keyboard-hint">Shift + Space start/stop · Ctrl + Space cancel</p><button className="type-link" onClick={() => { if (recording) { recognition.current?.cancel(); levelMonitor.current?.stop(); levelMonitor.current = null; setAudioLevel(0); setRecording(false); setStopping(false) }; setTyping(value => !value) }}>{typing ? 'Close typing' : 'Type instead'}</button></div>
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
      if (result.saved_request_id) { onChanged?.(); startUndoWindow() }
      replyAndContinue(result.reply_ta, result.reply_en)
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not reach Munshi. Check your connection and try again.') }
    finally { busy.current = false; setLoading(false) }
  }
}

// The rows the shop query returned, as they are (SQL computed them). Name + number rows also get a bar chart.
function ReplyTable({ table }: { table: NonNullable<Reply['table']> }) {
  const rows = table.rows.slice(0, 20)
  const label = (column: string) => column.replace(/_/g, ' ')
  const numeric = table.columns.length === 2 && rows.length > 1 && rows.every(row => row[1] !== null && row[1] !== '' && Number.isFinite(Number(row[1])))
  const money = /inr|amount|total|sales|revenue|price|value|outstanding|paid|cost|profit/i.test(table.columns[1] ?? '')
  return <div className="reply-table">
    {numeric && <DotList label={label(table.columns[1])} unit={money ? { kind: 'inr' } : { kind: 'count', label: '' }} rows={rows.map(row => ({ name: String(row[0] ?? '—'), value: Number(row[1]) }))} />}
    <div className="transaction-table-wrap"><table className="transaction-table"><thead><tr>{table.columns.map(column => <th key={column}>{label(column)}</th>)}</tr></thead>
      <tbody>{rows.map((row, index) => <tr key={index}>{row.map((cell, column) => <td key={column}>{cell ?? '—'}</td>)}</tr>)}</tbody></table></div>
    {table.rows.length > rows.length && <p className="settings-description">Showing {rows.length} of {table.rows.length} rows.</p>}
  </div>
}

function MicIcon() { return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none"><rect x="9" y="3" width="6" height="12" rx="3" stroke="currentColor" strokeWidth="2"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3m-4 0h8" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/></svg> }
function proposalSummary(proposal: NonNullable<Reply['proposal']>) {
  if (proposal.type === 'voice_operations') return proposal.name ?? 'Review the requested operations'
  if (proposal.type === 'product_change') return `Change ${proposal.item_label}: ${proposal.name}`
  if (proposal.type === 'move') return `Move ${proposal.qty} ${proposal.unit} ${proposal.item_label}`
  if (proposal.type === 'shortage') return `Record a showcase shortage for ${proposal.item_label ?? 'this product'}`
  if (proposal.type === 'bill' && proposal.lines?.length) return `Complete bill: ${proposal.lines.map(line => `${line.qty} ${line.unit} ${line.item_label}`).join(', ')} · ₹${proposal.amount_inr}`
  if (proposal.type === 'bill') return `Complete bill: ${proposal.qty} ${proposal.unit} ${proposal.item_label} · ₹${proposal.amount_inr}`
  if (proposal.type === 'purchase') return `Receive ${proposal.qty} ${proposal.unit} ${proposal.item_label} from ${proposal.name} · ₹${proposal.amount_inr}`
  if (proposal.type === 'payment') return `${proposal.kind === 'supplier' ? 'Pay' : 'Receive'} ₹${proposal.amount_inr} by ${proposal.method} ${proposal.kind === 'supplier' ? 'to' : 'from'} ${proposal.name}`
  if (proposal.type === 'credit_policy') return `Set ${proposal.name}'s ${proposal.policy_type} credit limit to ₹${proposal.amount_inr}`
  if (proposal.type === 'add_item') return `Add ${proposal.item_label} with unknown price and zero stock`
  if (proposal.type === 'add_contact') return `Add ${proposal.kind ?? 'contact'} ${proposal.name ?? ''}`
  return 'Confirm this operation'
}

function whatsappDraftText(link: string) {
  try { return new URL(link).searchParams.get('text') || 'WhatsApp message draft' }
  catch { return 'WhatsApp message draft' }
}
