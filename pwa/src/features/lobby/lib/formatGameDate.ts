const DAY_MS = 24 * 60 * 60 * 1000

/** "hoy", "ayer", "hace 3 días"; a partir de una semana, la fecha. */
export function formatGameDate(iso: string, language: string, now = new Date()): string {
  const date = new Date(iso)
  // Días de calendario en la zona del usuario, no bloques de 24 horas.
  const midnight = (d: Date) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate())
  const days = Math.round((midnight(now) - midnight(date)) / DAY_MS)

  if (days < 7) {
    return new Intl.RelativeTimeFormat(language, { numeric: 'auto' }).format(-days, 'day')
  }
  return new Intl.DateTimeFormat(language, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(date)
}
