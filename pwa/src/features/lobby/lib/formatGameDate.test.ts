import { describe, expect, it } from 'vitest'
import { formatGameDate } from './formatGameDate'

const now = new Date(2026, 11, 28, 0, 30)
const at = (day: number, hour = 12) => new Date(2026, 11, day, hour).toISOString()

describe('formatGameDate', () => {
  it('cuenta días de calendario, no bloques de 24 horas', () => {
    expect(formatGameDate(at(28, 0), 'es', now)).toBe('hoy')
    // Una hora y media antes, pero ya era ayer.
    expect(formatGameDate(at(27, 23), 'es', now)).toBe('ayer')
    expect(formatGameDate(at(25), 'es', now)).toBe('hace 3 días')
    expect(formatGameDate(at(27), 'en', now)).toBe('yesterday')
  })

  it('muestra la fecha a partir de una semana', () => {
    expect(formatGameDate(at(22), 'es', now)).toBe('hace 6 días')
    expect(formatGameDate(at(21), 'es', now)).toMatch(/21 dic 2026/)
  })
})
