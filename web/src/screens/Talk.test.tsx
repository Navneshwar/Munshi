import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Talk from './Talk'

const mocks = vi.hoisted(() => ({ askMunshi: vi.fn(), interpret: vi.fn(), confirm: vi.fn(), getHealth: vi.fn(), getPayments: vi.fn(), getCustomerCredit: vi.fn(), createSpeechRecognition: vi.fn(), createAudioTranscription: vi.fn(), transcribeAudio: vi.fn() }))

vi.mock('../api', () => ({
  interpret: mocks.interpret,
  askMunshi: mocks.askMunshi,
  getHealth: mocks.getHealth,
  getPayments: mocks.getPayments,
  getCustomerCredit: mocks.getCustomerCredit,
  transcribeAudio: mocks.transcribeAudio,
  cancel: vi.fn(),
  confirm: mocks.confirm,
  undoRequest: vi.fn(),
}))

vi.mock('../voice/stt', () => ({ createSpeechRecognition: mocks.createSpeechRecognition, createAudioTranscription: mocks.createAudioTranscription, speechRecognitionSupported: () => true }))

describe('Talk follow-up input', () => {
  beforeEach(() => {
    mocks.askMunshi.mockReset().mockResolvedValue({ session_id: 'ask-session', reply_ta: '', reply_en: 'The selling price is ₹320.' })
    mocks.interpret.mockReset()
    mocks.interpret.mockResolvedValue({ reply_ta: 'Showcase-la 2, godown-la 8.', reply_en: 'Showcase 2, godown 8.' })
    mocks.getHealth.mockReset().mockResolvedValue({ keys: { voice_stt_ready: false } })
    mocks.confirm.mockReset().mockResolvedValue({ reply_ta: 'Maathitten.', reply_en: 'Updated.' })
    mocks.getCustomerCredit.mockReset().mockResolvedValue({})
    mocks.createSpeechRecognition.mockReset().mockReturnValue({ supported: true, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() })
    mocks.createAudioTranscription.mockReset().mockReturnValue({ supported: true, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() })
    mocks.transcribeAudio.mockReset()
  })

  it('sends report questions to Ask Munshi and keeps its conversation', async () => {
    mocks.interpret.mockResolvedValue({ intent: 'ask_business', reply_ta: '', reply_en: 'Needs AI.' })
    render(<Talk />)
    expect(screen.queryByRole('button', { name: 'Ask Munshi' })).toBeNull() // one input, no mode tabs
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Last week evlo vithom?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await screen.findByText('The selling price is ₹320.')
    expect(mocks.askMunshi).toHaveBeenCalledWith('Last week evlo vithom?', undefined)
    mocks.interpret.mockResolvedValue({ intent: 'unknown', reply_ta: '', reply_en: 'Please clarify.' })
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'And its cost?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(mocks.askMunshi).toHaveBeenCalledWith('And its cost?', 'ask-session'))
  })

  it('routes a spoken tab command locally without calling the transaction or AI APIs', async () => {
    let heard: (result: { text: string }) => void = () => undefined
    mocks.createSpeechRecognition.mockImplementation((callback: typeof heard) => {
      heard = callback
      return { supported: true, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() }
    })
    const navigate = vi.fn()
    render(<Talk onNavigate={navigate} />)
    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))
    heard({ text: 'open billing' })
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('Billing'))
    expect(mocks.interpret).not.toHaveBeenCalled()
    expect(mocks.askMunshi).not.toHaveBeenCalled()
  })

  it('keeps a pending transfer intact when asked to change tabs', async () => {
    mocks.interpret.mockResolvedValueOnce({ reply_ta: '', reply_en: 'Move five bolts?', proposal: { id: 91, type: 'move', item_label: 'Bolts', qty: 5, unit: 'pcs', from: 'godown', to: 'showcase' } })
    const navigate = vi.fn()
    render(<Talk onNavigate={navigate} />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'move 5 bolts to showcase' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await screen.findByRole('button', { name: 'Confirm' })
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'open billing' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Confirm or cancel')
    expect(screen.getByRole('button', { name: 'Confirm' })).toBeTruthy()
    expect(navigate).not.toHaveBeenCalled()
    expect(mocks.interpret).toHaveBeenCalledTimes(1)
    expect(mocks.confirm).not.toHaveBeenCalled()
  })

  it('keeps counter answers on the counter path and shows the counter reply if Ask Munshi is down', async () => {
    mocks.interpret.mockResolvedValueOnce({ intent: 'ask_stock', reply_ta: 'Showcase-la 2, godown-la 8.', reply_en: 'Showcase 2, godown 8.' })
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'PVC pipe evlo irukku?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await screen.findByText('Showcase 2, godown 8.')
    expect(mocks.askMunshi).not.toHaveBeenCalled()
    mocks.interpret.mockResolvedValueOnce({ intent: 'ask_business', reply_ta: '', reply_en: 'This question needs AI.' })
    mocks.askMunshi.mockRejectedValueOnce(new Error('Groq key not set'))
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Who owes me the most?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await screen.findByText('This question needs AI.')
  })

  it('lets Ask Munshi answer a question the counter rules could not use', async () => {
    mocks.interpret.mockResolvedValue({ intent: 'sale', reply_ta: 'Sariya kekkala, innoru thadava sollunga.', reply_en: "I didn't hear clearly, please say it again.", not_understood: true })
    mocks.askMunshi.mockResolvedValue({ session_id: 's1', reply_ta: '', reply_en: '4 items had no sales this month.' })
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'eththanai item 1 koota sale aakala?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('4 items had no sales this month.')).toBeTruthy()
    expect(mocks.askMunshi).toHaveBeenCalledWith('eththanai item 1 koota sale aakala?', undefined)
  })

  it('hands-free: sends after the turn, then listens again; "pothum" turns it off', async () => {
    let browserResult: (result: { text: string }) => void = () => undefined
    const start = vi.fn()
    mocks.createSpeechRecognition.mockImplementation((onResult: typeof browserResult) => { browserResult = onResult; return { supported: true, start, stop: vi.fn(), cancel: vi.fn() } })
    render(<Talk />)
    fireEvent.click(screen.getByRole('switch', { name: 'Hands-free' }))
    expect(start).toHaveBeenCalledTimes(1)
    browserResult({ text: 'anchor bolt evlo irukku' })
    await screen.findByText('Showcase 2, godown 8.')
    await waitFor(() => expect(start).toHaveBeenCalledTimes(2))
    browserResult({ text: 'pothum' })
    expect(await screen.findByText('Hands-free off.')).toBeTruthy()
    expect(mocks.interpret).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('switch', { name: 'Hands-free' }).getAttribute('aria-checked')).toBe('false')
  })

  it('shows the rows of a shop query as a table and a chart under the answer', async () => {
    mocks.interpret.mockResolvedValue({ intent: 'ask_business', reply_ta: '', reply_en: 'Ask Munshi' })
    mocks.askMunshi.mockResolvedValue({ session_id: 's2', reply_ta: '', reply_en: 'Fan Belt A42 sold the most.', table: { columns: ['name', 'units_sold'], rows: [['Fan Belt A42', 429], ['GI Clamp', 330]] } })
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'which items sold the most' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Fan Belt A42 sold the most.')).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'units sold' })).toBeTruthy()
    expect(screen.getByRole('list', { name: /units sold/ })).toBeTruthy()
  })

  it('fills the type box from an example without sending it', () => {
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Last week evlo vithom?' }))
    expect((screen.getByLabelText('Type what happened') as HTMLInputElement).value).toBe('Last week evlo vithom?')
    expect(mocks.interpret).not.toHaveBeenCalled()
  })

  it('routes an unrecognized operation into the approved tool workflow', async () => {
    mocks.interpret.mockResolvedValue({ intent: 'unknown', reply_ta: '', reply_en: 'Please clarify.' })
    mocks.askMunshi.mockResolvedValue({ session_id: 'ops-session', reply_ta: '', reply_en: 'Review price change.', proposal: { id: 'price-proposal', type: 'product_change', item_label: 'Belt A38', name: 'selling price: 300 → 320' } })
    const changed = vi.fn()
    render(<Talk onChanged={changed} />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Change belt price to 320' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await screen.findByText('Review price change.')
    expect(mocks.confirm).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }))
    await waitFor(() => expect(changed).toHaveBeenCalledOnce())
    expect(mocks.confirm.mock.calls[0][0]).toBe('price-proposal')
  })

  it('uses configured server speech recognition before browser recognition', async () => {
    mocks.getHealth.mockResolvedValue({ keys: { voice_stt_ready: true } })
    render(<Talk />)
    await waitFor(() => expect(mocks.getHealth).toHaveBeenCalledOnce())
    await mocks.getHealth.mock.results[0].value
    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))

    expect(mocks.createAudioTranscription).toHaveBeenCalledWith(expect.any(Function), mocks.transcribeAudio, expect.any(Function))
    expect(mocks.createSpeechRecognition).not.toHaveBeenCalled()
  })

  it('switches to browser recognition after configured server ASR fails', async () => {
    let serverResult: (result: { text: string; error?: string; reason?: string }) => void = () => undefined
    mocks.getHealth.mockResolvedValue({ keys: { voice_stt_ready: true } })
    mocks.createAudioTranscription.mockImplementation((onResult: (result: { text: string; error?: string }) => void) => {
      serverResult = onResult
      return { supported: true, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() }
    })
    render(<Talk />)
    await mocks.getHealth.mock.results[0]?.value
    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))
    serverResult({ text: '', error: 'Speech transcription failed.', reason: 'server' })
    expect((await screen.findByRole('alert')).textContent).toContain('try browser speech')

    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))
    expect(mocks.createSpeechRecognition).toHaveBeenCalledOnce()
  })

  it('sends a one-word answer to the backend', async () => {
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: '8mm' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))

    await waitFor(() => expect(mocks.interpret).toHaveBeenCalledWith('8mm', undefined, undefined, expect.any(String)))
    expect(await screen.findByText('Showcase 2, godown 8.')).toBeTruthy()
    expect(screen.getByText('8mm').closest('.user-message')).toBeTruthy()
    expect(screen.getByText('Showcase 2, godown 8.').closest('.munshi-message')).toBeTruthy()
  })

  it('shows and confirms a customer credit policy proposal', async () => {
    mocks.interpret.mockResolvedValueOnce({
      reply_ta: 'Kumar-ku monthly credit limit set pannattuma?',
      reply_en: "Set Kumar's monthly credit limit to ₹5000?",
      proposal: { id: 'proposal-1', type: 'credit_policy', customer_id: 'customer-1', kind: 'customer', name: 'Kumar', amount_inr: 5000, policy_type: 'monthly' },
    })
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'set Kumar monthly credit limit to 5000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText("Set Kumar's monthly credit limit to ₹5000")).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }))
    await waitFor(() => expect(mocks.confirm).toHaveBeenCalledWith('proposal-1', expect.any(String)))
    expect(mocks.getCustomerCredit).toHaveBeenCalledWith('customer-1')
  })

  it('offers the WhatsApp order link for "Ravi-ku anuppu"', async () => {
    mocks.interpret.mockResolvedValue({ reply_ta: 'Ravi-ku order WhatsApp-la ready.', reply_en: 'Order for Ravi is ready on WhatsApp.', wa_link: 'https://wa.me/919000000001?text=order' })
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Ravi-ku anuppu' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect((await screen.findByRole('link', { name: 'Send on WhatsApp' })).getAttribute('href')).toBe('https://wa.me/919000000001?text=order')
    expect(screen.getByText('order')).toBeTruthy()
  })

  it('clears the typed box after sending', async () => {
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Idha maranthudu' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await screen.findByText('Showcase 2, godown 8.')
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))

    expect((screen.getByLabelText('Type what happened') as HTMLInputElement).value).toBe('')
  })

  it('speaks replies by default when the browser can speak', async () => {
    const speak = vi.fn((utterance: { onend?: () => void }) => utterance.onend?.())
    Object.assign(window, {
      speechSynthesis: { speak, cancel: vi.fn(), getVoices: () => [] },
      SpeechSynthesisUtterance: class { text: string; constructor(text: string) { this.text = text } },
    })
    try {
      render(<Talk />)
      fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
      fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'anchor bolt evlo irukku' } })
      fireEvent.click(screen.getByRole('button', { name: 'Send' }))

      await screen.findByText('Showcase 2, godown 8.')
      expect(screen.getByRole('switch', { name: 'Spoken replies' }).getAttribute('aria-checked')).toBe('true')
      expect(screen.queryByRole('button', { name: /^Voice (on|off)$/ })).toBeNull()
      expect(speak).toHaveBeenCalledTimes(1)
      fireEvent.click(screen.getByRole('switch', { name: 'Spoken replies' }))
      expect(screen.getByRole('switch', { name: 'Spoken replies' }).getAttribute('aria-checked')).toBe('false')
    } finally {
      Reflect.deleteProperty(window, 'speechSynthesis')
      Reflect.deleteProperty(window, 'SpeechSynthesisUtterance')
    }
  })

  it('speaks the read-back of a proposal, not only plain answers', async () => {
    const speak = vi.fn((utterance: { onend?: () => void }) => utterance.onend?.())
    Object.assign(window, { speechSynthesis: { speak, cancel: vi.fn(), getVoices: () => [] }, SpeechSynthesisUtterance: class { text: string; constructor(text: string) { this.text = text } } })
    mocks.interpret.mockResolvedValue({ reply_ta: '5 box anchor bolt showcase-ku, sari-ya?', reply_en: 'Move 5 boxes to showcase?', proposal: { id: 1, type: 'move', qty: 5, unit: 'box', item_label: 'Anchor bolt', from: 'godown', to: 'showcase' } })
    try {
      render(<Talk />)
      fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
      fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: '5 box anchor bolt godown-la irundhu showcase-ku' } })
      fireEvent.click(screen.getByRole('button', { name: 'Send' }))
      await screen.findByText('Move 5 boxes to showcase?')
      await waitFor(() => expect(speak).toHaveBeenCalledOnce())
      expect((speak.mock.calls[0][0] as unknown as { text: string }).text).toBe('Move 5 boxes to showcase?')
    } finally {
      Reflect.deleteProperty(window, 'speechSynthesis')
      Reflect.deleteProperty(window, 'SpeechSynthesisUtterance')
    }
  })

  it('shows the guess Munshi used in You said', async () => {
    mocks.interpret.mockResolvedValueOnce({ reply_ta: 'Edhu?', reply_en: 'Which one?', heard: 'fan belt a38' })
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'hand belt 838' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))

    expect(await screen.findByText('fan belt a38')).toBeTruthy()
  })

  it('keeps earlier turns visible when a new command is sent', async () => {
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'anchor bolt evlo irukku' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Showcase 2, godown 8.')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Murugan filter kettaaru' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(mocks.interpret).toHaveBeenCalledTimes(2))
    expect(screen.getAllByText('anchor bolt evlo irukku').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Showcase 2, godown 8.').length).toBeGreaterThan(0)
  })

  it('starts and stops recording with the microphone button and supports cancel', async () => {
    const recognition = { supported: true, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() }
    mocks.createSpeechRecognition.mockReturnValue(recognition)
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))
    expect(recognition.start).toHaveBeenCalledOnce()
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeTruthy()
    expect(screen.getByRole('img', { name: 'Live microphone volume' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Stop recording' }))
    expect(recognition.stop).toHaveBeenCalledOnce()
  })

  it('opens typed input after two failed recordings in a row and sends nothing', async () => {
    mocks.createSpeechRecognition.mockImplementation((onResult: (result: { text: string; error?: string }) => void) => ({
      supported: true, start: () => onResult({ text: '', error: 'Speech recognition had a problem. Please try again.' }), stop: vi.fn(), cancel: vi.fn(),
    }))
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))
    expect(screen.getByRole('alert').textContent).toContain('Speech recognition had a problem')
    expect(screen.queryByLabelText('Type what happened')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))
    expect(await screen.findByLabelText('Type what happened')).toBeTruthy()
    expect(mocks.interpret).not.toHaveBeenCalled()
  })

  it('says "Sariya kekkala" for a one-word recording, sends nothing, and keeps server speech on', async () => {
    let serverResult: (result: { text: string; error?: string; reason?: string }) => void = () => undefined
    mocks.getHealth.mockResolvedValue({ keys: { voice_stt_ready: true } })
    mocks.createAudioTranscription.mockImplementation((onResult: typeof serverResult) => {
      serverResult = onResult
      return { supported: true, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() }
    })
    render(<Talk />)
    await mocks.getHealth.mock.results[0]?.value
    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))
    serverResult({ text: 'bolt' })
    expect((await screen.findByRole('alert')).textContent).toContain('Sariya kekkala')
    expect(mocks.interpret).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))
    serverResult({ text: '', error: 'Please speak for at least one second.', reason: 'unclear' })
    expect(mocks.createAudioTranscription).toHaveBeenCalledTimes(2)
    expect(mocks.createSpeechRecognition).not.toHaveBeenCalled()
  })

  it('tells the owner when the 30-second limit cut the recording', async () => {
    let browserResult: (result: { text: string; cutOff?: boolean }) => void = () => undefined
    mocks.createSpeechRecognition.mockImplementation((onResult: typeof browserResult) => { browserResult = onResult; return { supported: true, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() } })
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))
    browserResult({ text: 'anchor bolt evlo irukku', cutOff: true })
    expect(await screen.findByText(/Recording stopped at the 100-second limit/)).toBeTruthy()
    await waitFor(() => expect(mocks.interpret).toHaveBeenCalled())
  })

  it('cancels a recording without sending it', () => {
    const recognition = { supported: true, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() }
    mocks.createSpeechRecognition.mockReturnValue(recognition)
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Start recording' }))
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(recognition.cancel).toHaveBeenCalledOnce()
    expect(mocks.interpret).not.toHaveBeenCalled()
    expect(screen.getByRole('alert').textContent).toContain('Nothing was sent')
  })

  it('keeps empty input from being sent', () => {
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))

    expect(screen.getByRole('button', { name: 'Send' }).hasAttribute('disabled')).toBe(true)
    expect(mocks.interpret).not.toHaveBeenCalled()
  })

  it('shows backend errors and clears the loading state', async () => {
    mocks.interpret.mockRejectedValueOnce(new Error('Service unavailable'))
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Anchor bolt evlo irukku' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))

    expect((await screen.findByRole('alert')).textContent).toContain('Service unavailable')
  })

  it('retries a failed voice turn with the same idempotency key', async () => {
    mocks.interpret.mockRejectedValueOnce(new Error('Network unavailable')).mockResolvedValueOnce({ reply_ta: 'Seri.', reply_en: 'Done.' })
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Sold 1 pipe' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Retry' }))

    await waitFor(() => expect(mocks.interpret).toHaveBeenCalledTimes(2))
    expect(mocks.interpret.mock.calls[1][3]).toBe(mocks.interpret.mock.calls[0][3])
  })

  it('starts the request undo countdown from the response time', async () => {
    const time = vi.spyOn(Date, 'now').mockReturnValueOnce(0).mockReturnValue(100000)
    mocks.interpret.mockResolvedValueOnce({ reply_ta: 'Noted.', reply_en: 'Request saved.', saved_request_id: 1 })
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Truck air filter illa' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))

    expect(await screen.findByRole('button', { name: 'Undo (10s)' })).toBeTruthy()
    time.mockRestore()
  })

  it('shows Undo when choosing an item saves a refused request', async () => {
    const time = vi.spyOn(Date, 'now').mockReturnValueOnce(0).mockReturnValue(100000)
    mocks.interpret
      .mockResolvedValueOnce({ reply_ta: 'Edhu?', reply_en: 'Which one?', candidates: [{ item_id: 7, label: 'Truck oil filter' }] })
      .mockResolvedValueOnce({ reply_ta: 'Noted.', reply_en: 'Request saved.', saved_request_id: 1 })
    const changed = vi.fn()
    render(<Talk onChanged={changed} />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Customer asked for truck oil filter but illa' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Truck oil filter' }))

    expect(await screen.findByRole('button', { name: 'Undo (10s)' })).toBeTruthy()
    expect(mocks.interpret).toHaveBeenLastCalledWith('Customer asked for truck oil filter but illa', 7, undefined, expect.any(String))
    expect(changed).toHaveBeenCalledOnce()
    time.mockRestore()
  })

  it('offers counter, report and navigation examples without all-caps labels', () => {
    render(<Talk />)
    expect(document.querySelectorAll('.example-chip').length).toBe(7)
    expect(screen.getByRole('button', { name: 'Open billing' })).toBeTruthy()
    expect(screen.queryByText('MUNSHI SAYS')).toBeNull()
    expect(screen.queryByText('You said')?.className ?? 'sr-only').toContain('sr-only')
  })

  it('fixes what was heard with one inline edit, from Change on the confirm card', async () => {
    mocks.interpret.mockResolvedValueOnce({
      reply_ta: 'Kumar-ku monthly credit limit set pannattuma?',
      reply_en: "Set Kumar's monthly credit limit to ₹5000?",
      proposal: { id: 'proposal-1', type: 'credit_policy', customer_id: 'customer-1', kind: 'customer', name: 'Kumar', amount_inr: 5000, policy_type: 'monthly' },
    })
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'kumar credit 5000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await screen.findByRole('button', { name: 'Confirm' })
    // While a confirm card waits, "Change" is the only way to edit; there is no second Edit button.
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Change' }))
    const input = screen.getByLabelText('Edit transcript') as HTMLInputElement
    expect(input.value).toBe('kumar credit 5000')
    fireEvent.change(input, { target: { value: 'kumar credit 6000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(mocks.interpret).toHaveBeenLastCalledWith('kumar credit 6000', undefined, undefined, expect.any(String)))
  })

  it('offers Edit under a reply with nothing to confirm, and Cancel closes the editor', async () => {
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'anchor bolt evlo irukku' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await screen.findByText('Showcase 2, godown 8.')
    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
    expect(screen.getByLabelText('Edit transcript')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByLabelText('Edit transcript')).toBeNull()
  })

  it('starts the welcome screen at its top and scrolls to the newest message once there is one', async () => {
    const scrollTo = vi.fn()
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', { configurable: true, value: scrollTo })
    try {
      render(<Talk />)
      expect(scrollTo).not.toHaveBeenCalled()
      fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
      fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'anchor bolt evlo irukku' } })
      fireEvent.click(screen.getByRole('button', { name: 'Send' }))
      await screen.findByText('Showcase 2, godown 8.')
      expect(scrollTo).toHaveBeenCalled()
    } finally {
      Reflect.deleteProperty(HTMLElement.prototype, 'scrollTo')
    }
  })
})
