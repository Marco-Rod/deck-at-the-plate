import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { PitchSelectorPanel } from './PitchSelectorPanel'

describe('PitchSelectorPanel', () => {
  it('renders the repertoire and reports the selected pitch', () => {
    const onSelectPitch = vi.fn()
    render(
      <PitchSelectorPanel
        repertoire={[
          { pitch_type: '4FB', velocity: 96, control: 70, movement: 55 },
          { pitch_type: 'SL', velocity: 84, control: 65, movement: 82 },
        ]}
        selectedPitch="4FB"
        onSelectPitch={onSelectPitch}
      />,
    )

    expect(screen.getByRole('button', { name: /4FB\s*96 MPH/i })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(screen.getByRole('button', { name: /SL\s*84 MPH/i }))
    expect(onSelectPitch).toHaveBeenCalledWith('SL')
  })
})
