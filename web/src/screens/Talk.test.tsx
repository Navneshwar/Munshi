import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Talk from './Talk'

const mocks = vi.hoisted(() => ({ interpret: vi.fn(), createSpeechRecognition: vi.fn() }))

vi.mock('../api', () => ({
  interpret: mocks.interpret,
  cancel: vi.fn(),
  confirm: vi.fn(),
  undoRequest: vi.fn(),
}))

vi.mock('../voice/stt', () => ({ createSpeechRecognition: mocks.createSpeechRecognition, speechRecognitionSupported: () => true }))

describe('Talk follow-up input', () => {
  beforeEach(() => {
    mocks.interpret.mockReset()
    mocks.interpret.mockResolvedValue({ reply_ta: 'Showcase-la 2, godown-la 8.', reply_en: 'Showcase 2, godown 8.' })
    mocks.createSpeechRecognition.mockReset().mockReturnValue({ supported: true, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() })
  })

  it('sends a one-word answer to the backend', async () => {
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: '8mm' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))

    await waitFor(() => expect(mocks.interpret).toHaveBeenCalledWith('8mm'))
    expect(await screen.findByText('Showcase 2, godown 8.')).toBeTruthy()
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

      expect(await screen.findByRole('button', { name: 'Voice on' })).toBeTruthy()
      expect(speak).toHaveBeenCalledTimes(1)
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

  it('starts voice only after dragging the mic to the screen centre and keeps the lock until Stop', async () => {
    const original = HTMLElement.prototype.setPointerCapture
    Object.defineProperty(HTMLElement.prototype, 'setPointerCapture', { configurable: true, value: vi.fn() })
    const recognition = { supported: true, start: vi.fn(), stop: vi.fn(), cancel: vi.fn() }
    mocks.createSpeechRecognition.mockReturnValue(recognition)
    try {
      render(<Talk />)
      const mic = screen.getByRole('button', { name: 'Drag microphone to centre' })
      fireEvent.pointerDown(mic, { pointerId: 1, pointerType: 'touch', clientX: 200, clientY: 700 })
      fireEvent.pointerMove(mic, { pointerId: 1, pointerType: 'touch', clientX: 200, clientY: 500 })
      expect(mocks.createSpeechRecognition).not.toHaveBeenCalled()
      fireEvent.pointerMove(mic, { pointerId: 1, pointerType: 'touch', clientX: 200, clientY: 300 })

      expect(mocks.createSpeechRecognition).toHaveBeenCalledOnce()
      expect(await screen.findByRole('button', { name: 'Stop recording' })).toBeTruthy()
      fireEvent.pointerUp(mic, { pointerId: 1, pointerType: 'touch' })
      expect(recognition.stop).not.toHaveBeenCalled()
      fireEvent.click(screen.getByRole('button', { name: 'Stop recording' }))
      expect(recognition.stop).toHaveBeenCalledOnce()
    } finally {
      if (original) Object.defineProperty(HTMLElement.prototype, 'setPointerCapture', { configurable: true, value: original })
      else Reflect.deleteProperty(HTMLElement.prototype, 'setPointerCapture')
    }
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
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: 'Customer asked for truck oil filter but illa' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Truck oil filter' }))

    expect(await screen.findByRole('button', { name: 'Undo (10s)' })).toBeTruthy()
    expect(mocks.interpret).toHaveBeenLastCalledWith('Customer asked for truck oil filter but illa', 7)
    time.mockRestore()
  })
})
