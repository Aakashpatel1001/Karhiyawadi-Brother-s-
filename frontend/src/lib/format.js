const ZONE = 'Asia/Kolkata'
const rupee = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2, minimumFractionDigits: 2 })
const rupeeWhole = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
const plain = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 })

/** ₹1,23,456 or ₹1,23,456.50: paise only when there are any */
export const money = (value) => {
  const n = Math.round(Number(value || 0) * 100) / 100 || 0
  return (Number.isInteger(n) ? rupeeWhole : rupee).format(n)
}
export const compactMoney = (value) => {
  const n = Number(value || 0)
  const abs = Math.abs(n)
  const short = (d, unit) => `₹${plain.format(Math.round((n / d) * 10) / 10)}${unit}`
  if (abs >= 1e7) return short(1e7, 'Cr')
  if (abs >= 1e5) return short(1e5, 'L')
  if (abs >= 1e4) return short(1e3, 'K')
  return `₹${plain.format(Math.round(n))}`
}
export const number = (value) => plain.format(Number(value || 0))
export const percent = (value) => (value === null || value === undefined ? '–' : `${Number(value).toFixed(1)}%`)
export const qty = (value, unit) => `${number(value)} ${unit}`

/** 0.02 kg is hard to picture, so also say 20 g */
export const smallUnit = (value, unit) => {
  const n = Number(value)
  const small = { kg: 'g', litre: 'ml' }[unit]
  return small && n > 0 && n < 1 ? `${number(n * 1000)} ${small}` : ''
}

export const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: ZONE }).format(new Date())
const parse = (iso) => { const [y, m, d] = iso.split('-').map(Number); return new Date(Date.UTC(y, m - 1, d)) }
const toIso = (date) => date.toISOString().slice(0, 10)
export const addDays = (iso, days) => { const d = parse(iso); d.setUTCDate(d.getUTCDate() + days); return toIso(d) }
/** First day of the month, some months ago */
export const monthsBack = (count) => { const d = parse(today()); return toIso(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - count, 1))) }
const dateWith = (options) => { const f = new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', ...options }); return (iso) => f.format(parse(iso)) }
export const date = dateWith({ day: '2-digit', month: '2-digit', year: 'numeric' })
export const dayMonth = dateWith({ day: 'numeric', month: 'short' })
export const longDate = dateWith({ weekday: 'long', day: 'numeric', month: 'long' })
export const monthName = dateWith({ month: 'short', year: '2-digit' })
const clock = new Intl.DateTimeFormat('en-IN', { timeZone: ZONE, hour: 'numeric', minute: '2-digit', hour12: true })
const stampDay = new Intl.DateTimeFormat('en-GB', { timeZone: ZONE, day: '2-digit', month: '2-digit', year: 'numeric' })
export const time = (stamp) => clock.format(new Date(stamp)).toUpperCase()
export const dateTime = (stamp) => `${stampDay.format(new Date(stamp))}, ${time(stamp)}`
export const isoDay = (stamp) => new Intl.DateTimeFormat('en-CA', { timeZone: ZONE }).format(new Date(stamp))

export const PRESETS = {
  today: 'Today', yesterday: 'Yesterday', week: 'Last 7 days', month: 'This month', lastMonth: 'Last month', custom: 'Custom dates',
}
export function presetRange(key) {
  const now = today()
  const first = `${now.slice(0, 8)}01`
  if (key === 'yesterday') return { from: addDays(now, -1), to: addDays(now, -1) }
  if (key === 'week') return { from: addDays(now, -6), to: now }
  if (key === 'month') return { from: first, to: now }
  if (key === 'lastMonth') { const last = addDays(first, -1); return { from: `${last.slice(0, 8)}01`, to: last } }
  return { from: now, to: now }
}
export const rangeText = ({ from, to }) => (from === to ? date(from) : `${date(from)} to ${date(to)}`)

export const UNITS = ['cup', 'piece', 'plate', 'box', 'packet', 'kg', 'g', 'litre', 'ml', 'dozen']
export const METHODS = { cash: 'Cash', upi: 'UPI' }

/** A phone on plain http has no crypto.randomUUID, so build one from random bytes. */
export function newKey() {
  if (crypto.randomUUID) return crypto.randomUUID()
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('')
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`
}
