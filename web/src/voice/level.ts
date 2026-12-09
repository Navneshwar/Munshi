export type AudioLevelController = { start(): void; stop(): void }

export function createAudioLevelMonitor(onLevel: (level: number) => void, source?: MediaStream): AudioLevelController {
  let stream = source ?? null
  let context: AudioContext | null = null
  let sourceNode: MediaStreamAudioSourceNode | null = null
  let analyser: AnalyserNode | null = null
  let frame = 0
  let stopped = false
  let lastLevelUpdate = Number.NEGATIVE_INFINITY
  const ownsStream = !source

  function close() {
    if (frame) window.cancelAnimationFrame(frame)
    frame = 0
    sourceNode?.disconnect()
    analyser?.disconnect()
    sourceNode = null
    analyser = null
    if (context && context.state !== 'closed') void context.close().catch(() => undefined)
    context = null
    if (ownsStream) stream?.getTracks().forEach(track => track.stop())
    stream = null
    onLevel(0)
  }

  return {
    start() {
      if (context || stopped) return
      stopped = false
      if (!window.AudioContext) return
      const open = stream
        ? Promise.resolve(stream)
        : navigator.mediaDevices?.getUserMedia({ audio: { noiseSuppression: true, echoCancellation: true, autoGainControl: true } })
      if (!open) return
      void open.then(media => {
        if (stopped) { if (ownsStream) media.getTracks().forEach(track => track.stop()); return }
        stream = media
        try {
          context = new AudioContext()
          analyser = context.createAnalyser()
          analyser.fftSize = 256
          sourceNode = context.createMediaStreamSource(media)
          sourceNode.connect(analyser)
          const samples = new Uint8Array(analyser.fftSize)
          const sample = () => {
            if (!analyser || stopped) return
            analyser.getByteTimeDomainData(samples)
            const meanSquare = samples.reduce((sum, value) => {
              const amplitude = (value - 128) / 128
              return sum + amplitude * amplitude
            }, 0) / samples.length
            const now = performance.now()
            if (now - lastLevelUpdate >= 40) {
              lastLevelUpdate = now
              onLevel(Math.min(1, Math.sqrt(meanSquare) * 3.2))
            }
            frame = window.requestAnimationFrame(sample)
          }
          void context.resume().catch(() => undefined)
          sample()
        } catch {
          close()
        }
      }).catch(() => { if (!stopped) onLevel(0) })
    },
    stop() {
      stopped = true
      close()
    },
  }
}
