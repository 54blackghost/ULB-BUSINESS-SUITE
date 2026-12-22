import { describe, expect, it } from 'vitest'

import { addDays, elapsed, formatDuration, loadPercent, parseDuration, weekStart } from './worktime.js'

describe('parseDuration', () => {
  it('comprend les écritures courantes', () => {
    expect(parseDuration('1h30')).toBe(90)
    expect(parseDuration('1 h 30')).toBe(90)
    expect(parseDuration('2h')).toBe(120)
    expect(parseDuration('45m')).toBe(45)
    expect(parseDuration('45')).toBe(45)
    expect(parseDuration('1:15')).toBe(75)
    expect(parseDuration('1,5h')).toBe(90)
    expect(parseDuration('0.25')).toBe(15)
  })

  it('refuse le reste, zéro et plus de 24 h', () => {
    for (const value of ['', 'abc', '0', '1h75', '25:00', '1441', '-5', '1e3', '30h']) {
      expect(parseDuration(value)).toBeNull()
    }
    expect(parseDuration('24h')).toBe(1440)
  })
})

describe('formatDuration / elapsed', () => {
  it('affiche des durées lisibles', () => {
    expect(formatDuration(0)).toBe('0 min')
    expect(formatDuration(45)).toBe('45 min')
    expect(formatDuration(60)).toBe('1 h')
    expect(formatDuration(65)).toBe('1 h 05')
  })

  it('calcule le temps écoulé du minuteur', () => {
    const start = '2026-12-23T08:00:00Z'
    expect(elapsed(start, Date.parse('2026-12-23T09:02:03Z'))).toBe('01:02:03')
    expect(elapsed(start, Date.parse('2026-12-23T07:00:00Z'))).toBe('00:00:00')
  })
})

describe('semaines', () => {
  it('trouve le lundi, y compris depuis un dimanche', () => {
    expect(weekStart('2026-12-23')).toBe('2026-12-21') // mercredi
    expect(weekStart('2026-12-27')).toBe('2026-12-21') // dimanche
    expect(weekStart('2026-12-21')).toBe('2026-12-21')
    expect(addDays('2026-12-28', 7)).toBe('2027-01-04')
  })

  it('calcule la charge', () => {
    expect(loadPercent(1200, 2400)).toBe(50)
    expect(loadPercent(10, 0)).toBeNull()
  })
})
