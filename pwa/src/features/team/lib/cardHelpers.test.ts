import { describe, expect, it } from 'vitest'
import { bestCardFor } from '@/features/team/lib/cardHelpers'
import { battingOverall, pitchingOverall } from '@/shared/lib/playerPositions'

const slugger = { card: { id: 'twp', overall: 95, pitching_overall: 70 } }
const ace = { card: { id: 'ace', overall: 80, pitching_overall: 80 } }

describe('bestCardFor', () => {
  it('elige al pitcher solo por su pitcheo', () => {
    expect(bestCardFor([slugger, ace], () => true, pitchingOverall)?.id).toBe('ace')
  })

  it('elige al bateador designado solo por su bateo', () => {
    const twoWayAce = { card: { id: 'twp', overall: 95, batting_overall: 60 } }
    const hitter = { card: { id: 'dh', overall: 75, batting_overall: 75 } }
    expect(bestCardFor([twoWayAce, hitter], () => true, battingOverall)?.id).toBe('dh')
  })

  it('usa el overall por defecto', () => {
    expect(bestCardFor([slugger, ace], () => true)?.id).toBe('twp')
  })

  it('cae al overall si el servidor no envía el de pitcheo', () => {
    expect(pitchingOverall({ overall: 80 })).toBe(80)
  })
})
