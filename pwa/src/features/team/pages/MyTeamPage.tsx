import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { useTranslation } from 'react-i18next'
import { useTeamStore, selectTeam } from '@/features/team/store'
import { useRosterStore, selectInventory, selectLineup } from '@/features/team/rosterStore'
import { bestCardFor } from '@/features/team/lib/cardHelpers'
import { PlayerCard as PlayerCardComponent } from '@/features/cards/components/PlayerCard'
import { Button, Spinner } from '@/shared/ui'
import type { PlayerCard } from '@/shared/api/types'
import {
  battingOverall,
  isPitcherCard,
  isTwoWayCard,
  pitchingOverall,
} from '@/shared/lib/playerPositions'

interface FieldSlot {
  id: string
  nameKey: string
}

const FIELD_SECTORS: Array<{ nameKey: string; slots: FieldSlot[] }> = [
  {
    nameKey: 'team.sector.outfield',
    slots: [
      { id: 'LF', nameKey: 'team.slot.lf' },
      { id: 'CF', nameKey: 'team.slot.cf' },
      { id: 'RF', nameKey: 'team.slot.rf' },
    ],
  },
  {
    nameKey: 'team.sector.infield',
    slots: [
      { id: '3B', nameKey: 'team.slot.3b' },
      { id: 'SS', nameKey: 'team.slot.ss' },
      { id: '2B', nameKey: 'team.slot.2b' },
      { id: '1B', nameKey: 'team.slot.1b' },
    ],
  },
  {
    nameKey: 'team.sector.battery',
    slots: [
      { id: 'P', nameKey: 'team.slot.p' },
      { id: 'C', nameKey: 'team.slot.c' },
      { id: 'DH', nameKey: 'team.slot.dh' },
    ],
  },
]

type SavingStatus = 'saving' | 'saved' | 'queued' | 'error' | null

export function MyTeamPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const team = useTeamStore(selectTeam)
  const inventory = useRosterStore(selectInventory)
  const remoteLineup = useRosterStore(selectLineup)
  const { load, updateLineup, hasLoaded, loading } = useRosterStore()

  const [lineup, setLineup] = useState<Record<string, string>>({})
  const [prevRemote, setPrevRemote] = useState<typeof remoteLineup>(null)
  const [activeSlot, setActiveSlot] = useState<string>('P')
  const [savingStatus, setSavingStatus] = useState<SavingStatus>(null)

  if (
    remoteLineup !== prevRemote &&
    remoteLineup?.slots &&
    Object.keys(remoteLineup.slots).length > 0
  ) {
    setPrevRemote(remoteLineup)
    setLineup((current) => (Object.keys(current).length === 0 ? remoteLineup.slots : current))
  }

  const inv = useMemo(() => inventory ?? [], [inventory])

  const assignedCardIds = useMemo(
    () => new Set(Object.values(lineup).filter(Boolean) as string[]),
    [lineup],
  )

  const availableForSelectedSlot = useMemo(() => {
    if (!activeSlot) return []
    const currentId = lineup[activeSlot]
    return inv
      .filter((item) => {
        const card = item.card
        const isTWP = isTwoWayCard(card)
        if (!isTWP && assignedCardIds.has(card.id) && card.id !== currentId) return false
        if (activeSlot === 'P') return isPitcherCard(card)
        if (activeSlot === 'DH') return !isPitcherCard(card) || isTWP
        return card.position === activeSlot
      })
      .sort((a, b) => {
        // Solo las cartas de dos vías cambian de valor según el puesto.
        const rating = activeSlot === 'P' ? pitchingOverall : battingOverall
        return rating(b.card) - rating(a.card)
      })
  }, [inv, activeSlot, assignedCardIds, lineup])

  const cardById = useMemo(
    () => new Map(inv.map((i) => [i.card.id, i.card] as const)),
    [inv],
  )

  useEffect(() => {
    void load()
  }, [load])

  if (!hasLoaded || loading) {
    return <Spinner label={t('common.loading')} className="min-h-screen py-20" />
  }

  const syncLineup = async (next: Record<string, string>) => {
    setLineup(next)
    setSavingStatus('saving')
    try {
      const result = await updateLineup(next)
      setSavingStatus(result)
      setTimeout(() => setSavingStatus(null), 2000)
    } catch {
      setSavingStatus('error')
    }
  }

  const autoAssignLineup = async () => {
    const assigned: Record<string, string> = {}
    const usedCardIds = new Set<string>()

    const allSlots = FIELD_SECTORS.flatMap((s) => s.slots)

    for (const slot of allSlots) {
      if (slot.id === 'DH' || slot.id === 'P') continue
      const match = bestCardFor(inv, (c) => !usedCardIds.has(c.id) && c.position === slot.id)
      if (match) {
        assigned[slot.id] = match.id
        usedCardIds.add(match.id)
      }
    }

    const pitcher = bestCardFor(inv, isPitcherCard, pitchingOverall)
    if (pitcher) {
      assigned['P'] = pitcher.id
      if (!isTwoWayCard(pitcher)) usedCardIds.add(pitcher.id)
    }

    const dh = bestCardFor(
      inv,
      (c) => isTwoWayCard(c) || (!usedCardIds.has(c.id) && !isPitcherCard(c)),
      battingOverall,
    )
    if (dh) assigned['DH'] = dh.id

    await syncLineup(assigned)
  }

  const handleSelectCardForSlot = async (card: PlayerCard) => {
    const next = { ...lineup }
    for (const [s, c] of Object.entries(next)) {
      if (c === card.id && s !== activeSlot && !isTwoWayCard(card)) {
        delete next[s]
      }
    }
    next[activeSlot] = card.id
    await syncLineup(next)
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      className="team-screen mx-auto flex min-h-screen w-full max-w-7xl flex-col justify-between px-2 py-3 sm:px-4 sm:py-4"
    >
      {/* CABECERA DEL CLUB */}
      <header className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b-2 border-koshien-gold pb-3">
        <div className="flex min-w-0 items-center gap-3 sm:gap-4">
          {team ? (
            <div
              className="flex h-14 w-14 flex-shrink-0 items-center justify-center rounded-full border-2 border-white/20 font-sports text-xl text-white shadow-lg sm:h-16 sm:w-16 sm:text-2xl"
              style={{ backgroundColor: team.primary_color }}
            >
              {team.short_name}
            </div>
          ) : null}
          <div className="min-w-0">
            <div className="mb-0.5 flex flex-wrap items-center gap-2">
              <span className="font-vintage text-[10px] uppercase tracking-widest text-koshien-gold sm:text-xs">
                {team ? `${team.city} • ${team.stadium_name}` : t('team.subtitle')}
              </span>
              {savingStatus ? (
                <span
                  role={savingStatus === 'error' ? 'alert' : 'status'}
                  aria-live={savingStatus === 'error' ? 'assertive' : 'polite'}
                  aria-atomic="true"
                  className={`rounded border px-1.5 py-0.5 font-vintage text-[9px] uppercase tracking-widest ${
                    savingStatus === 'error'
                      ? 'animate-pulse border-red-400 text-red-400'
                      : savingStatus === 'queued'
                        ? 'border-amber-400 bg-koshien-dark text-amber-300'
                        : 'animate-pulse border-koshien-gold bg-koshien-green text-koshien-gold'
                  }`}
                >
                  {savingStatus === 'saving'
                    ? t('team.saving')
                    : savingStatus === 'saved'
                      ? t('team.saved')
                      : savingStatus === 'queued'
                        ? t('team.queued')
                      : t('team.save_error')}
                </span>
              ) : null}
            </div>
            <h1 className="truncate font-sports text-3xl uppercase leading-none tracking-wide text-koshien-chalk sm:text-4xl">
              {team ? team.name : t('team.title')}
            </h1>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            onClick={() => void autoAssignLineup()}
            className="border border-koshien-gold bg-koshien-green text-koshien-gold hover:bg-koshien-light-green"
          >
            {t('team.auto_lineup')}
          </Button>
          <Button
            variant="ghost"
            onClick={() => navigate('/lobby')}
            className="border border-koshien-border text-koshien-chalk hover:border-koshien-gold"
          >
            {t('team.back_lobby')}
          </Button>
        </div>
      </header>

      {/* CAMPO + CANDIDATOS */}
      <main className="grid grid-cols-1 gap-4 lg:grid-cols-12 lg:items-stretch">
        {/* VISTA DEL CAMPO */}
        <section className="relative flex flex-col justify-around overflow-hidden rounded-xl border-2 border-koshien-border bg-koshien-dark p-4 shadow-2xl lg:col-span-9">
          <div className="pointer-events-none absolute inset-0 z-0 flex items-center justify-center opacity-20 select-none">
            <DiamondField />
          </div>

          <span className="relative z-10 mb-3 block font-vintage text-[10px] font-bold uppercase tracking-widest text-koshien-gold sm:text-xs">
            {t('team.click_position')}
          </span>

          <div className="relative z-10 space-y-3">
            {FIELD_SECTORS.map((sector) => (
              <div key={sector.nameKey}>
                <span className="mb-1 block border-b border-koshien-border/60 pb-0.5 font-vintage text-[9px] uppercase tracking-widest text-koshien-gold/80">
                  {t(sector.nameKey)}
                </span>
                <div className="flex flex-wrap justify-center gap-3">
                  {sector.slots.map((slot) => {
                    const assignedId = lineup[slot.id]
                    const assigned = assignedId ? cardById.get(assignedId) : undefined
                    const isSelected = activeSlot === slot.id
                    const isTWP = Boolean(assigned && isTwoWayCard(assigned))

                    return (
                      <button
                        key={slot.id}
                        type="button"
                        aria-pressed={isSelected}
                        onClick={() => setActiveSlot(slot.id)}
                        className={`flex min-h-[88px] min-w-[160px] max-w-[220px] flex-1 flex-col justify-between rounded border-2 p-2.5 text-left backdrop-blur-md transition-all focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-koshien-gold ${
                          isSelected
                            ? 'scale-105 border-koshien-gold bg-koshien-green/90 shadow-[0_0_15px_rgba(197,160,89,0.4)]'
                            : assigned
                              ? 'border-koshien-border bg-koshien-dark/85 hover:border-koshien-cream/50'
                              : 'border-dashed border-red-500/50 bg-red-950/20 hover:border-red-400/70'
                        }`}
                      >
                        <div className="flex w-full items-center justify-between border-b border-white/10 pb-0.5 text-[10px] font-bold text-koshien-gold">
                          <span className="flex items-center gap-1">
                            {slot.id}
                            {isTWP ? (
                              <span className="rounded bg-koshien-gold px-1 font-extrabold text-koshien-dark">TWP</span>
                            ) : null}
                          </span>
                          <span className="truncate font-vintage text-[9px] font-normal text-koshien-cream/60">
                            {t(slot.nameKey)}
                          </span>
                        </div>

                        {assigned ? (
                          <div className="mt-1 w-full text-left">
                            <div className="truncate font-sports text-lg uppercase leading-tight text-koshien-chalk">
                              {assigned.name}
                            </div>
                            <span className="font-vintage text-[10px] text-koshien-cream/70">
                              {assigned.overall} OVR | C:{assigned.contact} P:{assigned.power}
                            </span>
                          </div>
                        ) : (
                          <span className="my-auto block py-1 text-center font-sports text-xs font-bold uppercase text-red-400">
                            [ {t('team.empty_slot')} ]
                          </span>
                        )}
                      </button>
                    )
                  })}
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* PANEL DE CANDIDATOS */}
        <aside className="flex flex-col rounded-xl border-2 border-koshien-border bg-koshien-dark p-3 shadow-2xl lg:col-span-3">
          <div className="mb-3 border-b border-koshien-border pb-2">
            <span className="block font-vintage text-[10px] uppercase tracking-widest text-koshien-cream/60">
              {t('team.candidates_for')}
            </span>
            <h2 className="font-sports text-xl uppercase text-koshien-gold">
              {t('team.position')}: {activeSlot}
            </h2>
          </div>

          <div className="max-h-[50vh] space-y-4 overflow-y-auto pr-1">
            {availableForSelectedSlot.length === 0 ? (
              <p className="py-8 text-center font-vintage text-xs text-koshien-cream/70">
                {t('team.no_candidates', { pos: activeSlot })}
              </p>
            ) : (
              availableForSelectedSlot.map((item) => (
                <CandidateRow
                  key={item.inventory_id}
                  card={item.card}
                  selected={lineup[activeSlot] === item.card.id}
                  onSelect={() => void handleSelectCardForSlot(item.card)}
                />
              ))
            )}
          </div>
        </aside>
      </main>

      <footer className="mt-4 text-center font-vintage text-[9px] uppercase tracking-widest text-koshien-muted sm:text-[10px]">
        KOSHIEN LINEUP & FIELD ENGINE • 2026
      </footer>
    </motion.div>
  )
}

function DiamondField() {
  return (
    <svg viewBox="0 0 400 400" className="h-[480px] w-[480px]">
      <path d="M 200 350 L 50 150 A 210 210 0 0 1 350 150 Z" fill="none" stroke="#C5A059" strokeWidth="2" strokeDasharray="4 4" />
      <line x1="200" y1="350" x2="30" y2="130" stroke="#C5A059" strokeWidth="2" />
      <line x1="200" y1="350" x2="370" y2="130" stroke="#C5A059" strokeWidth="2" />
      <polygon points="200,350 280,270 200,190 120,270" fill="none" stroke="#C5A059" strokeWidth="2" />
      <circle cx="200" cy="270" r="18" fill="none" stroke="#C5A059" strokeWidth="1.5" />
      <polygon points="200,352 193,345 193,340 207,340 207,345" fill="#C5A059" />
    </svg>
  )
}

function CandidateRow({
  card,
  selected,
  onSelect,
}: {
  card: PlayerCard
  selected: boolean
  onSelect: () => void
}) {
  return (
    <PlayerCardComponent
      card={card}
      size="compact"
      selected={selected}
      onSelect={onSelect}
    />
  )
}
