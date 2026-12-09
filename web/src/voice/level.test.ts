import { afterEach, describe, expect, it, vi } from 'vitest'
import { createAudioLevelMonitor } from './level'

describe('microphone level monitor', () => {
  afterEach(() => {
    Reflect.deleteProperty(navigator, 'mediaDevices')
    Reflect.deleteProperty(window, 'AudioContext')
    vi.restoreAllMocks()
  })

  it('reports changing microphone volume and releases its audio resources', async () => {
    const track = { stop: vi.fn() }
    const stream = { getTracks: () => [track] } as unknown as MediaStream
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockResolvedValue(stream) } })
    const analyser = {
      fftSize: 256,
      getByteTimeDomainData: (values: Uint8Array) => { values.fill(128); values[0] = 255 },
      disconnect: vi.fn(),
    } as unknown as AnalyserNode
    const source = { connect: vi.fn(), disconnect: vi.fn() } as unknown as MediaStreamAudioSourceNode
    const context = {
      state: 'running', createAnalyser: vi.fn(() => analyser), createMediaStreamSource: vi.fn(() => source),
      resume: vi.fn().mockResolvedValue(undefined), close: vi.fn().mockResolvedValue(undefined),
    }
    Object.defineProperty(window, 'AudioContext', { configurable: true, value: class { constructor() { return context } } })
    vi.spyOn(window, 'requestAnimationFrame').mockReturnValue(1)
    const onLevel = vi.fn()
    const monitor = createAudioLevelMonitor(onLevel)
    monitor.start()

    await vi.waitFor(() => expect(onLevel).toHaveBeenCalled())
    expect(onLevel.mock.calls.at(-1)?.[0]).toBeGreaterThan(0)
    monitor.stop()
    expect(track.stop).toHaveBeenCalledOnce()
    expect(source.disconnect).toHaveBeenCalledOnce()
    expect(analyser.disconnect).toHaveBeenCalledOnce()
    expect(context.close).toHaveBeenCalledOnce()
    expect(onLevel).toHaveBeenLastCalledWith(0)
  })
})
