import { describe, expect, it, vi } from 'vitest'
import { interpret, parseApiDate, transcribeAudio } from './api'

describe('API timestamps', () => {
  it('treats timezone-free backend timestamps as UTC', () => {
    expect(parseApiDate('2026-11-28T08:04:24').toISOString()).toBe('2026-11-28T08:04:24.000Z')
  })

  it('preserves timestamps that already include a timezone', () => {
    expect(parseApiDate('2026-11-28T08:04:24+05:30').toISOString()).toBe('2026-11-28T02:34:24.000Z')
  })
})

describe('interpret', () => {
  it("sends Chrome's other guesses only when there are some", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ reply_ta: '', reply_en: '' }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    await interpret('hand belt 838', undefined, ['fan belt a38'])
    await interpret('8mm')
    vi.unstubAllGlobals()

    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ text: 'hand belt 838', alternatives: ['fan belt a38'] })
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ text: '8mm' })
  })

  it('sends an idempotency key for retries', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ reply_ta: '', reply_en: '' }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    await interpret('Sold 1 pipe', undefined, undefined, 'voice-turn-1')
    vi.unstubAllGlobals()

    expect(fetchMock.mock.calls[0][1].headers['Idempotency-Key']).toBe('voice-turn-1')
  })

  it('posts raw audio and returns a transcript', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ text: 'Anchor bolt' }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const audio = new Blob(['audio'], { type: 'audio/webm' })
    await expect(transcribeAudio(audio)).resolves.toEqual({ text: 'Anchor bolt' })
    vi.unstubAllGlobals()

    expect(fetchMock.mock.calls[0][0]).toBe('/api/stt')
    expect(fetchMock.mock.calls[0][1].body).toBe(audio)
  })
})
