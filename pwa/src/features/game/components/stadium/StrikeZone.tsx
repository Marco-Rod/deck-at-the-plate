import { motion } from 'framer-motion'
import type { PlayerRole } from '@/shared/api/types'
import styles from '../../pages/StadiumPage.module.css'

interface StrikeZoneProps {
  selectedZone: number
  setSelectedZone: (zone: number) => void
  selectedPitch?: string
  role: PlayerRole
  disabled: boolean
}

const ZONES = [1, 2, 3, 4, 5, 6, 7, 8, 9]

export function StrikeZone({
  selectedZone,
  setSelectedZone,
  selectedPitch,
  role,
  disabled,
}: StrikeZoneProps) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.3, delay: 0.35 }}
      className={`${styles.strikeZonePanel} flex flex-col ${disabled ? 'pointer-events-none opacity-40' : ''}`}
    >
      <div className={styles.strikeZoneTitle}>
        {role === 'PITCHER' ? 'ELIGE ZONA' : 'ZONA DE STRIKE'}
      </div>
      <div className="flex flex-1 items-center justify-center">
        <div className={`${styles.strikeZoneGrid} grid aspect-square w-full grid-cols-3`}>
          {ZONES.map((zone) => {
            const isSelected = zone === selectedZone
            const showPitch = role === 'PITCHER' && isSelected && selectedPitch
            return (
              <motion.button
                key={zone}
                type="button"
                disabled={disabled}
                aria-pressed={isSelected}
                aria-label={`Zona ${zone}`}
                onClick={() => setSelectedZone(zone)}
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                layoutId={`zone-${zone}`}
                className={`${styles.strikeZoneCell} ${isSelected ? styles.strikeZoneCellSelected : ''} zone-ripple flex items-center justify-center transition-all focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-koshien-gold`}
              >
                {showPitch ? (
                  <span className="px-0.5 font-sports text-[10px] font-bold leading-tight text-koshien-gold sm:text-xs lg:text-[9px]">
                    {selectedPitch}
                  </span>
                ) : (
                  <span className="font-sports text-xs font-bold text-koshien-chalk sm:text-sm lg:text-[9px]">
                    {isSelected ? '🎯' : ''}
                  </span>
                )}
              </motion.button>
            )
          })}
        </div>
      </div>
    </motion.div>
  )
}
