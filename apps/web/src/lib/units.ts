// Lengths typed the way site teams measure: millimetres (3800), metres (3.8 m), feet-inches (12'6", 12' 6, 12ft 6in) or decimal feet (12.5 ft).
// With unit 'ft' a bare number is feet (12.5 → 3810 mm); with 'mm' a bare number is millimetres. Returns whole mm, or null if unreadable.
export function parseLength(text: string, unit: 'mm' | 'ft' = 'mm'): number | null {
  const t = text.trim().toLowerCase().replace(/[’′]/g, "'").replace(/[”″]/g, '"').replace(/''/g, '"')
  if (!t) return null
  let m = t.match(/^(\d+(?:\.\d+)?)\s*(?:'|ft|feet)\s*(?:(\d+(?:\.\d+)?)\s*(?:"|in|inch|inches)?)?$/)
  if (m) return Math.round(Number(m[1]) * 304.8 + (m[2] ? Number(m[2]) * 25.4 : 0))
  m = t.match(/^(\d+(?:\.\d+)?)\s*(?:"|in|inch|inches)$/)
  if (m) return Math.round(Number(m[1]) * 25.4)
  m = t.match(/^(\d+(?:\.\d+)?)\s*m$/)
  if (m) return Math.round(Number(m[1]) * 1000)
  m = t.match(/^(\d+(?:\.\d+)?)\s*mm$/)
  if (m) return Math.round(Number(m[1]))
  m = t.match(/^(\d+(?:\.\d+)?)$/)
  if (m) return Math.round(unit === 'ft' ? Number(m[1]) * 304.8 : Number(m[1]))
  return null
}

/** mm → 12'-6" (site style). */
export function ftin(mm: number): string {
  const inch = mm / 25.4; let ft = Math.floor(inch / 12); let i = Math.round(inch - ft * 12)
  if (i === 12) { ft += 1; i = 0 }
  return ft ? `${ft}'-${i}"` : `${i}"`
}
