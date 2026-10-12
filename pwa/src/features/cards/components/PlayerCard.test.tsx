import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { PlayerCard } from './PlayerCard'

const styles = readFileSync(resolve(process.cwd(), 'src/features/cards/components/PlayerCard.css'), 'utf8')

const pitcher = {
  id: 'card-1',
  team_id: 'team-1',
  team_abbreviation: 'AXO',
  team_name: 'Axolotes',
  team_primary_color: '#0d7a8a',
  team_secondary_color: '#f5c242',
  name: 'Luz Herrera',
  number: '17',
  position: 'SP',
  overall: 89,
  rarity: 'GOLD' as const,
  is_two_way: false,
  bat_side: 'S' as const,
  throw_hand: 'L' as const,
  power: 42,
  contact: 48,
  velocity: 94,
  control: 86,
  movement: 90,
  repertoire: [],
}

describe('PlayerCard', () => {
  it('usa los colores de franquicia, rareza y manos de la carta', () => {
    render(<PlayerCard card={pitcher} />)

    const card = screen.getByLabelText(/Luz Herrera, SP, OVR 89/i)
    expect(card).toHaveClass('player-card--gold')
    expect(card).toHaveStyle({ '--card-team-primary': '#f5c242' })
    expect(card).toHaveTextContent('L/S')
    expect(card).toHaveTextContent('VEL')
    expect(card).toHaveTextContent('MOV')
  })

  it('expone selección accesible cuando recibe onSelect', () => {
    const onSelect = vi.fn()
    render(<PlayerCard card={pitcher} selected onSelect={onSelect} />)

    const card = screen.getByRole('button', { name: /Luz Herrera/i })
    fireEvent.keyDown(card, { key: 'Enter' })

    expect(card).toHaveAttribute('aria-pressed', 'true')
    expect(onSelect).toHaveBeenCalledOnce()
  })

  it('centra dorsal e identidad para evitar desplazamientos entre tamaños', () => {
    render(<PlayerCard card={pitcher} />)

    expect(styles).toMatch(/\.player-card__number[^}]*text-align:\s*center/)
    expect(styles).toMatch(/\.player-card__identity[^}]*text-align:\s*center/)
  })

  it('permite que el frente de un sobre llene la misma caja que su reverso', () => {
    expect(styles).toMatch(/\.pack-card__front \.player-card\.pack-card__player-card\s*\{[^}]*width:\s*100%[^}]*height:\s*100%[^}]*max-width:\s*none/s)
  })
})
