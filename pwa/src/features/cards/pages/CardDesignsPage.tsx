import { useMemo, useState } from 'react'
import type { PlayerCard as PlayerCardData } from '@/shared/api/types'
import { PlayerCard } from '@/features/cards/components/PlayerCard'
import './CardDesignsPage.css'

type LabCard = Omit<
  PlayerCardData,
  'team_primary_color' | 'team_secondary_color' | 'team_abbreviation' | 'team_name'
>

const SAMPLE_CARDS: LabCard[] = [
  { id: 'lab-common', team_id: 'lab-axo', name: 'Adrián Vega', number: '17', position: 'SP', overall: 78, rarity: 'COMMON', is_two_way: false, bat_side: 'R', throw_hand: 'R', power: 42, contact: 47, velocity: 78, control: 72, movement: 75, repertoire: [] },
  { id: 'lab-bronze', team_id: 'lab-axo', name: 'Marcus Rivera', number: '24', position: 'LF', overall: 76, rarity: 'BRONZE', is_two_way: false, bat_side: 'L', throw_hand: 'R', power: 76, contact: 79, velocity: 40, control: 45, movement: 40, repertoire: null },
  { id: 'lab-silver', team_id: 'lab-axo', name: 'Elías Torres', number: '8', position: 'C', overall: 83, rarity: 'SILVER', is_two_way: false, bat_side: 'S', throw_hand: 'R', power: 83, contact: 85, velocity: 45, control: 50, movement: 44, repertoire: null },
  { id: 'lab-gold', team_id: 'lab-axo', name: 'Javier Cruz', number: '11', position: '2B', overall: 87, rarity: 'GOLD', is_two_way: false, bat_side: 'R', throw_hand: 'R', power: 87, contact: 84, velocity: 48, control: 52, movement: 46, repertoire: null },
  { id: 'lab-diamond', team_id: 'lab-axo', name: 'Leo Santos', number: '3', position: 'CF', overall: 92, rarity: 'DIAMOND', is_two_way: false, bat_side: 'L', throw_hand: 'L', power: 92, contact: 90, velocity: 52, control: 54, movement: 50, repertoire: null },
]

function OriginalGoldReferenceCard() {
  return (
    <article className="dc-card dc-card--gold" style={{ '--delay': '0s' } as React.CSSProperties}>
      <div className="dc-card__edge" />
      <div className="dc-card__face">
        <div className="dc-card__grain" />
        <div className="dc-card__geometry" />
        <svg className="dc-card__seams" viewBox="0 0 100 310" aria-hidden="true">
          <path d="M88 -10 C28 65, 25 225, 91 320" />
        </svg>
        <div className="dc-card__header"><span className="dc-card__position">2B</span><span className="dc-card__micro">D · P</span></div>
        <div className="dc-card__number" data-number="11">11</div>
        <div className="dc-card__identity"><h2>Javier Cruz</h2><p>Pinecrest</p></div>
        <dl className="dc-card__stats">
          <div><dt>POW</dt><dd>87</dd></div>
          <div><dt>CON</dt><dd>84</dd></div>
          <div><dt>SPD</dt><dd>88</dd></div>
        </dl>
        <span className="dc-card__serial">DATP · 004</span>
      </div>
      <div className="dc-card__shine" />
    </article>
  )
}

export function CardDesignsPage() {
  const [primaryColor, setPrimaryColor] = useState('#0d7a8a')
  const [secondaryColor, setSecondaryColor] = useState('#f5c242')
  const cards = useMemo(
    () => SAMPLE_CARDS.map((card) => ({
      ...card,
      team_abbreviation: 'AXO',
      team_name: 'Axolotes de México',
      team_primary_color: primaryColor,
      team_secondary_color: secondaryColor,
    })),
    [primaryColor, secondaryColor],
  )

  return (
    <main className="dc-page">
      <div className="dc-page__atmosphere" aria-hidden="true" />
      <header className="dc-hero">
        <div className="dc-brand"><span>Deck</span> at the <strong>Plate</strong></div>
        <div className="dc-hero__rule" />
        <div>
          <p className="dc-eyebrow">Laboratorio de diseño · componente real</p>
          <h1>Misma franquicia. <em>Otra paleta.</em></h1>
          <p className="dc-intro">La paleta define el cuerpo de la carta; la rareza conserva el borde y acabado.</p>
        </div>
      </header>

      <section className="dc-controls" aria-label="Paleta de franquicia de demostración">
        <label>
          <span>Color primario</span>
          <input aria-label="Color primario" type="color" value={primaryColor} onChange={(event) => setPrimaryColor(event.target.value)} />
          <output>{primaryColor.toUpperCase()}</output>
        </label>
        <label>
          <span>Color secundario</span>
          <input aria-label="Color secundario" type="color" value={secondaryColor} onChange={(event) => setSecondaryColor(event.target.value)} />
          <output>{secondaryColor.toUpperCase()}</output>
        </label>
      </section>

      <section className="dc-grid" aria-label="Cartas de demostración por rareza">
        {cards.map((card) => (
          <div className="dc-design" key={card.id}>
            <PlayerCard card={card} size="default" />
            <h3>{card.rarity}</h3>
            <span className="dc-design__swatches" aria-label={`Paleta de ${card.team_abbreviation}`}>
              <i style={{ backgroundColor: primaryColor }} />
              <i style={{ backgroundColor: secondaryColor }} />
              <i className={`dc-design__rarity-swatch dc-design__rarity-swatch--${card.rarity.toLowerCase()}`} />
            </span>
          </div>
        ))}
      </section>

      <section className="dc-comparison" aria-label="Comparación entre carta dinámica y referencia original">
        <div>
          <p className="dc-eyebrow">Componente dinámico</p>
          <PlayerCard card={cards[3]!} size="default" />
        </div>
        <div>
          <p className="dc-eyebrow">Referencia estática original</p>
          <OriginalGoldReferenceCard />
        </div>
      </section>

      <footer className="dc-footer"><span /> Componente canónico de carta <span /></footer>
    </main>
  )
}
