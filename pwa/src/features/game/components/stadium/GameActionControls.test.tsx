import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { LanzarButton, TacticalCardsArea } from './GameActionControls'

describe('GameActionControls', () => {
  afterEach(cleanup)

  const cards = {
    t1: { id: 't1', name: 'Trampa de Efecto', target_role: 'PITCHER', description: '+15%' },
    t3: { id: 't3', name: 'Batazo de Contacto', target_role: 'BATTER', description: '+15%' },
  } as const
  const renderHand = (props: Partial<Parameters<typeof TacticalCardsArea>[0]> = {}) => {
    const onSelect = vi.fn()
    render(
      <TacticalCardsArea
        hand={['t1', 't3', 't1']}
        cards={cards}
        role="PITCHER"
        activeTacticId={null}
        selectedTacticalId={null}
        disabled={false}
        onSelect={onSelect}
        {...props}
      />,
    )
    return onSelect
  }

  it('muestra el nombre y sólo habilita las cartas del rol actual', () => {
    const onSelect = renderHand()
    fireEvent.click(screen.getAllByRole('button', { name: /Trampa de Efecto/i })[0]!)
    expect(onSelect).toHaveBeenCalledWith('t1')
    expect(screen.getByRole('button', { name: /Batazo de Contacto/i })).toBeDisabled()
  })

  it('resalta una sola copia y la suelta al volver a tocarla', () => {
    const onSelect = renderHand({ selectedTacticalId: 't1' })
    const copies = screen.getAllByRole('button', { name: /Trampa de Efecto/i })
    expect(copies.map((copy) => copy.getAttribute('aria-pressed'))).toEqual(['true', 'false'])
    fireEvent.click(copies[0]!)
    expect(onSelect).toHaveBeenCalledWith(null)
  })

  it('bloquea la mano cuando ya hay una táctica activa', () => {
    renderHand({ activeTacticId: 't1' })
    for (const card of screen.getAllByRole('button')) expect(card).toBeDisabled()
  })

  it('explica el efecto de la carta elegida', () => {
    renderHand({ selectedTacticalId: 't1', cards: { t1: { ...cards.t1, description: 'Efecto t1' } } })
    expect(screen.getByText('Efecto t1', { selector: 'p' })).toBeInTheDocument()
  })

  it('forwards the primary action', () => {
    const onClick = vi.fn()
    render(<LanzarButton label="Lanzar" onClick={onClick} />)
    fireEvent.click(screen.getByRole('button', { name: 'Lanzar' }))
    expect(onClick).toHaveBeenCalledOnce()
  })
})
