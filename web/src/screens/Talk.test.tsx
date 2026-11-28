import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Talk from './Talk'

const mocks = vi.hoisted(() => ({ interpret: vi.fn() }))

vi.mock('../api', () => ({
  interpret: mocks.interpret,
  cancel: vi.fn(),
  confirm: vi.fn(),
  undoRequest: vi.fn(),
}))

describe('Talk follow-up input', () => {
  beforeEach(() => {
    mocks.interpret.mockReset()
    mocks.interpret.mockResolvedValue({ reply_ta: 'Showcase-la 2, godown-la 8.', reply_en: 'Showcase 2, godown 8.' })
  })

  it('sends a one-word answer to the backend', async () => {
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))
    fireEvent.change(screen.getByLabelText('Type what happened'), { target: { value: '8mm' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))

    await waitFor(() => expect(mocks.interpret).toHaveBeenCalledWith('8mm'))
    expect(await screen.findByText('Showcase 2, godown 8.')).toBeTruthy()
  })

  it('keeps empty input from being sent', () => {
    render(<Talk />)
    fireEvent.click(screen.getByRole('button', { name: 'Type instead' }))

    expect(screen.getByRole('button', { name: 'Send' }).hasAttribute('disabled')).toBe(true)
    expect(mocks.interpret).not.toHaveBeenCalled()
  })
})
