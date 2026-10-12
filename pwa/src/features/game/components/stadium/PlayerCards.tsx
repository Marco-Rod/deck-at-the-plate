import type { ReactNode } from 'react'
import { motion } from 'framer-motion'
import { PlayerCard } from '@/features/cards/components/PlayerCard'
import type { PlayerCard as PlayerCardData } from '@/shared/api/types'
import styles from '../../pages/StadiumPage.module.css'
import type { BatterSummary, PitcherSummary } from './playerPanelTypes'

type GameCardSummary = PitcherSummary | BatterSummary

function fallbackCard(player: GameCardSummary, position: string): PlayerCardData {
  const isPitcher = 'velocity' in player
  return {
    id: player.id,
    team_id: null,
    name: player.name,
    number: player.number,
    position,
    overall: player.overall,
    rarity: player.rarity as PlayerCardData['rarity'],
    is_two_way: false,
    power: isPitcher ? 0 : player.power,
    contact: isPitcher ? 0 : player.contact,
    velocity: isPitcher ? player.velocity : 0,
    control: isPitcher ? player.control : 0,
    movement: isPitcher ? player.movement : 0,
    repertoire: isPitcher ? player.repertoire : null,
  }
}

interface GamePlayerCardProps {
  card?: PlayerCardData
  fallback: GameCardSummary
  position: string
  delay: number
  children?: ReactNode
}

function GamePlayerCard({ card, fallback, position, delay, children }: GamePlayerCardProps) {
  return (
    <motion.div
      className={`${styles.gamePlayerCard} flex h-full w-full flex-col items-center justify-center`}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay }}
    >
      <PlayerCard card={card ?? fallbackCard(fallback, position)} size="game" />
      {children}
    </motion.div>
  )
}

/**
 * Carta de enfrentamiento del lanzador. La identidad y atributos provienen de
 * la carta canónica; el estado transitorio (stamina y conteo) vive
 * fuera de ella para que la proporción de la colección se conserve.
 */
export function PitcherCard({ pitcher, card }: { pitcher: PitcherSummary; card?: PlayerCardData }) {
  return <GamePlayerCard card={card} fallback={pitcher} position="P" delay={0.3} />
}

export function BatterCard({
  batter,
  card,
}: {
  batter: BatterSummary
  card?: PlayerCardData
}) {
  return <GamePlayerCard card={card} fallback={batter} position="DH" delay={0.4} />
}
