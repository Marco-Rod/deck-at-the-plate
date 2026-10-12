import type { CSSProperties, KeyboardEvent } from 'react'
import type { PlayerCard as PlayerCardData } from '@/shared/api/types'
import { cardFranchiseLabel, isPitcherCard } from '@/shared/lib/playerPositions'
import './PlayerCard.css'

type CardSize = 'compact' | 'default' | 'showcase' | 'game'

type Props = {
  card: PlayerCardData
  size?: CardSize
  selected?: boolean
  onSelect?: () => void
  className?: string
}

const HAND_LABEL: Record<string, string> = {
  L: 'ZURDO',
  R: 'DERECHO',
  S: 'SWITCH',
}

function BaseballSeams() {
  return (
    <svg className="player-card__seams" viewBox="0 0 100 310" aria-hidden="true">
      <path d="M88 -10 C28 65, 25 225, 91 320" />
      {Array.from({ length: 13 }, (_, index) => {
        const y = 20 + index * 22
        const x = 65 - Math.abs(155 - y) * 0.12
        return <path key={y} d={`M${x - 7} ${y - 5} L${x + 5} ${y + 5} M${x - 5} ${y + 6} L${x + 7} ${y - 4}`} />
      })}
    </svg>
  )
}

function cardStats(card: PlayerCardData): Array<[string, number]> {
  if (card.is_two_way) {
    return [['POW', card.power], ['CON', card.contact], ['VEL', card.velocity], ['CTL', card.control]]
  }
  if (isPitcherCard(card)) {
    return [['VEL', card.velocity], ['CTL', card.control], ['MOV', card.movement]]
  }
  return [['POW', card.power], ['CON', card.contact]]
}

/**
 * Frente canónico de una carta de jugador.
 *
 * La franquicia define la paleta interna; la rareza solo define el marco y
 * el acabado. Las pantallas pueden variar tamaño e interacción sin recrear
 * otro diseño de carta.
 */
export function PlayerCard({
  card,
  size = 'default',
  selected = false,
  onSelect,
  className = '',
}: Props) {
  const rarity = card.rarity?.toUpperCase() ?? 'COMMON'
  const primary = card.team_primary_color ?? '#527991'
  const secondary = card.team_secondary_color ?? '#183141'
  const style = {
    // El diseño de referencia usa el secundario como acento/costura y el
    // primario como base/diagonales; se preserva esa jerarquía visual.
    '--card-team-primary': secondary,
    '--card-team-secondary': primary,
  } as CSSProperties

  const handleKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (onSelect && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault()
      onSelect()
    }
  }

  return (
    <article
      aria-label={`${card.name}, ${card.position}, OVR ${card.overall}`}
      aria-pressed={onSelect ? selected : undefined}
      className={`player-card player-card--${rarity.toLowerCase()} player-card--${size} ${selected ? 'player-card--selected' : ''} ${onSelect ? 'player-card--interactive' : ''} ${className}`}
      onClick={onSelect}
      onKeyDown={handleKeyDown}
      role={onSelect ? 'button' : undefined}
      style={style}
      tabIndex={onSelect ? 0 : undefined}
    >
      <div className="player-card__edge" />
      <div className="player-card__face">
        <div className="player-card__grain" />
        <div className="player-card__geometry" />
        <BaseballSeams />
        <header className="player-card__header">
          <span className="player-card__position-group">
            <span className="player-card__position">{card.position}</span>
            <span className="player-card__hands" aria-label={`Lanza ${HAND_LABEL[card.throw_hand ?? ''] ?? 'sin dato'}; batea ${HAND_LABEL[card.bat_side ?? ''] ?? 'sin dato'}`}>
              {card.throw_hand ?? '—'}/{card.bat_side ?? '—'}
            </span>
          </span>
          <span className="player-card__overall"><strong>{card.overall}</strong><small>OVR</small></span>
        </header>
        <div className="player-card__number" data-number={card.number}>{card.number}</div>
        <div className="player-card__identity">
          <h2>{card.name}</h2>
          <p>{cardFranchiseLabel(card)}</p>
        </div>
        <dl className="player-card__stats">
          {cardStats(card).map(([label, value]) => (
            <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
          ))}
        </dl>
      </div>
      <div className="player-card__shine" />
    </article>
  )
}
