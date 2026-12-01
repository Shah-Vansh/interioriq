import { describe, expect, it } from 'vitest'
import { ftin, parseLength } from './units'

describe('lengths typed on site', () => {
  it('reads feet-inches, feet, inches, metres and millimetres', () => {
    expect(parseLength(`12'6"`)).toBe(3810)
    expect(parseLength(`12' 6`)).toBe(3810)
    expect(parseLength('12ft 6in')).toBe(3810)
    expect(parseLength('12.5 ft')).toBe(3810)
    expect(parseLength('10\'')).toBe(3048)
    expect(parseLength('30"')).toBe(762)
    expect(parseLength('3.8 m')).toBe(3800)
    expect(parseLength('3800')).toBe(3800)
    expect(parseLength('12.5', 'ft')).toBe(3810)
    expect(parseLength('3800 mm', 'ft')).toBe(3800)
  })
  it('refuses what it cannot read', () => {
    for (const bad of ['', 'abc', '12-6', "12'6'7"]) expect(parseLength(bad)).toBeNull()
  })
  it('prints feet-inches like the drawings', () => {
    expect(ftin(1600)).toBe(`5'-3"`); expect(ftin(305)).toBe(`1'-0"`); expect(ftin(100)).toBe('4"')
  })
})
