import { ArrowLeft, ChevronRight, FileSpreadsheet, FileText } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { Card, Loaded, Page, RangePicker, useRange } from '../components/ui'
import { date, money, monthsBack, number, percent, today } from '../lib/format'
import { params, useLoad } from '../lib/hooks'

const GROUPS = [
  ['Profit', [['profit-loss', 'Profit and loss', 'Sales, costs and what you really earned'], ['product-profit', 'Product-wise profit', 'Which product earns the most']]],
  ['Sales', [['daily-sales', 'Daily sales', 'Bills, discount, cash and UPI for each day'], ['weekly-sales', 'Weekly sales', 'Monday to Sunday'], ['monthly-sales', 'Monthly sales', 'Month by month']]],
  ['Expenses', [['daily-expenses', 'Daily expenses', 'Stock, running costs and personal'], ['monthly-expenses', 'Monthly expenses', 'Month by month, with categories']]],
  ['Stock and cash', [['purchases', 'Inventory purchases', 'What you bought and what is left'], ['wastage', 'Wastage', 'Money lost on spoiled or unsold items'], ['cash-upi', 'Cash and UPI', 'Money in and out, and daily closings']]],
]

export function ReportList() {
  return (
    <Page title="Reports">
      <div className="grid gap-5 md:grid-cols-2">
        {GROUPS.map(([title, items]) => (
          <Card key={title} title={title}>
            <ul className="-mx-2 divide-y divide-line">{items.map(([key, name, about]) => (
              <li key={key}><Link to={`/reports/${key}`} className="flex min-h-14 items-center justify-between gap-3 rounded-lg px-2 py-2 hover:bg-cream"><span><span className="font-semibold">{name}</span><span className="block text-[0.9375rem] text-muted">{about}</span></span><ChevronRight size={20} aria-hidden className="shrink-0 text-muted" /></Link></li>
            ))}</ul>
          </Card>
        ))}
      </div>
    </Page>
  )
}

const RIGHT = new Set(['money', 'number', 'percent'])
const show = (value, type) => {
  if (value === null || value === undefined || value === '') return ['money', 'percent'].includes(type) ? '–' : ''
  return { money, number, percent, date }[type]?.(value) ?? value
}

export function ReportPage() {
  const { key } = useParams()
  const range = useRange(key.startsWith('monthly') ? 'custom' : 'month', { from: monthsBack(5), to: today() })
  const search = params(range.range)
  const query = useLoad(`reports/${key}/?${search}`)
  const file = 'inline-flex min-h-12 flex-1 items-center justify-center gap-2 rounded-full border border-line bg-beige px-5 font-semibold hover:bg-[#ecd9bd] sm:flex-none'
  return (
    <Page title={GROUPS.flatMap(([, items]) => items).find(([k]) => k === key)?.[1] || 'Report'}
      action={<Link to="/reports" className="inline-flex items-center gap-1.5 py-2 font-semibold text-carrot-deep"><ArrowLeft size={18} aria-hidden />All reports</Link>}>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <RangePicker state={range} />
        <div className="flex w-full gap-2 sm:w-auto">
          <a className={file} href={`/api/reports/${key}/?${search}&as=xlsx`} download><FileSpreadsheet size={18} aria-hidden />Excel</a>
          <a className={file} href={`/api/reports/${key}/?${search}&as=pdf`} download><FileText size={18} aria-hidden />PDF</a>
        </div>
      </div>
      <Loaded query={query}>{(report) => <div className="space-y-7">{report.sections.map((s) => <Section key={s.title} s={s} />)}</div>}</Loaded>
    </Page>
  )
}

function Section({ s }) {
  const statement = s.columns.length === 2
  const cell = (c, value) => <td key={c.key} className={`px-3 py-2.5 first:pl-4 last:pr-4 ${RIGHT.has(c.type) ? 'num text-right whitespace-nowrap' : 'min-w-24'}`}>{show(value, c.type)}</td>
  return (
    <section className={statement ? 'max-w-xl' : ''}>
      <h2 className="text-lg font-bold">{s.title}</h2>
      {s.note && <p className="mt-0.5 max-w-2xl text-muted">{s.note}</p>}
      {s.rows.length === 0 ? <p className="mt-2 rounded-2xl border border-dashed border-[#cdb28d] px-4 py-6 text-center text-muted">No records in these dates.</p> : (
        <div className="mt-2 overflow-x-auto rounded-2xl border border-line bg-paper" tabIndex={0} role="region" aria-label={s.title}>
          <table className="w-full text-left">
            {!statement && <thead className="bg-beige"><tr>{s.columns.map((c) => <th key={c.key} scope="col" className={`px-3 py-2.5 font-semibold whitespace-nowrap first:pl-4 last:pr-4 ${RIGHT.has(c.type) ? 'text-right' : ''}`}>{c.label}</th>)}</tr></thead>}
            <tbody>{s.rows.map((r, i) => <tr key={i} className={`border-t border-line first:border-t-0 ${r.strong ? 'bg-beige font-bold' : ''}`}>{s.columns.map((c) => cell(c, r[c.key]))}</tr>)}</tbody>
            {Object.keys(s.totals).length > 0 && <tfoot><tr className="border-t-2 border-cocoa font-bold">{s.columns.map((c, i) => (i === 0 ? <td key={c.key} className="px-4 py-2.5">Total</td> : c.key in s.totals ? cell(c, s.totals[c.key]) : <td key={c.key} />))}</tr></tfoot>}
          </table>
        </div>
      )}
    </section>
  )
}
