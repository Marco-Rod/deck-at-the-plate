import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { PitcherCard } from './PlayerCards'

const pitcher = {
  id: 'p1',
  name: 'Ace',
  number: '42',
  overall: 91,
  velocity: 94,
  control: 88,
  movement: 86,
  stamina: 80,
  fatigueBand: null,
  pitchCount: 4,
  rarity: 'GOLD',
  repertoire: null,
}

describe('PlayerCards', () => {
  it('renders the canonical pitcher card', () => {
    render(<PitcherCard pitcher={pitcher} />)

    expect(screen.getByLabelText('Ace, P, OVR 91')).toBeInTheDocument()
  })
})
