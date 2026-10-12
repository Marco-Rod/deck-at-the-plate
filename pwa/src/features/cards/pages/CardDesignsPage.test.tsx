import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CardDesignsPage } from './CardDesignsPage'

describe('CardDesignsPage', () => {
  it('propaga los controles de paleta a las cartas de demostración', () => {
    render(<CardDesignsPage />)

    const card = screen.getByLabelText(/Adrián Vega, SP, OVR 78/i)
    fireEvent.change(screen.getByLabelText('Color primario'), {
      target: { value: '#aa2244' },
    })

    expect(card).toHaveStyle({ '--card-team-secondary': '#aa2244' })
    expect(screen.getByText('#AA2244')).toBeInTheDocument()
    expect(screen.getByText('Referencia estática original')).toBeInTheDocument()
  })
})
