import { describe, expect, it } from 'vitest'
import { bestCardFor } from '@/features/team/lib/cardHelpers'
import { pitchingOverall } from '@/shared/lib/playerPositions'

const slugger = { card: { id: 'twp', overall: 95, pitching_overall: 70 } }
const ace = { card: { id: 'ace', overall: 80, pitching_overall: 80 } }

describe('bestCardFor', () => {
  it('elige al pitcher solo por su pitcheo', () => {
    expect(bestCardFor([slugger, ace], () => true, pitchingOverall)?.id).toBe('ace')
  })

  it('usa el overall por defecto', () => {
    expect(bestCardFor([slugger, ace], () => true)?.id).toBe('twp')
  })

  it('cae al overall si el servidor no envía el de pitcheo', () => {
    expect(pitchingOverall({ overall: 80 })).toBe(80)
  })
})
