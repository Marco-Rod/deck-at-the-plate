import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import i18n from '@/shared/lib/i18n'
import { SwingSelector } from './SwingSelector'

describe('SwingSelector', () => {
  afterEach(cleanup)

  it.each([
    ['game.swing_normal', 'NORMAL'],
    ['game.swing_power', 'POWER'],
    ['game.swing_take', 'TAKE'],
  ])('%s selects %s', (labelKey, swing) => {
    const onSelect = vi.fn()
    render(<SwingSelector selected="NORMAL" disabled={false} onSelect={onSelect} />)
    fireEvent.click(screen.getByRole('button', { name: i18n.t(labelKey) }))
    expect(onSelect).toHaveBeenCalledWith(swing)
  })

  it('marks the selected swing and explains it', () => {
    render(<SwingSelector selected="TAKE" disabled={false} onSelect={vi.fn()} />)
    expect(screen.getByRole('button', { name: i18n.t('game.swing_take') })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(screen.getByRole('button', { name: i18n.t('game.swing_normal') })).toHaveAttribute(
      'aria-pressed',
      'false',
    )
    expect(screen.getByText(i18n.t('game.swing_take_hint'))).toBeInTheDocument()
  })

  it('blocks changes while a play is being shown', () => {
    render(<SwingSelector selected="NORMAL" disabled onSelect={vi.fn()} />)
    screen.getAllByRole('button').forEach((button) => expect(button).toBeDisabled())
  })
})
