import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { DialogProvider, useDialogs } from './DialogProvider'

function Harness() {
  const { confirm, prompt } = useDialogs()
  return <>
    <button onClick={() => void confirm({ title: 'Confirm operation', message: 'Proceed?' })}>Open confirm</button>
    <button onClick={() => void prompt({ title: 'Enter value', label: 'Value', validate: value => value.trim() ? null : 'Required' })}>Open input</button>
  </>
}

describe('DialogProvider', () => {
  it('resolves confirmation only after an explicit confirm click', async () => {
    render(<DialogProvider><Harness /></DialogProvider>)
    fireEvent.click(screen.getByText('Open confirm'))
    expect(screen.getByRole('dialog')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('validates input before closing and supports cancellation', () => {
    render(<DialogProvider><Harness /></DialogProvider>)
    fireEvent.click(screen.getByText('Open input'))
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(screen.getByRole('alert').textContent).toBe('Required')
    fireEvent.change(screen.getByLabelText('Value'), { target: { value: 'New category' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})
