import { Image, Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ExpenseForm, KINDS } from '../components/ExpenseForm'
import { Badge, Button, Empty, IconButton, Loaded, Page, Pager, Paid, RangePicker, Records, Sheet, useMessages, useRange } from '../components/ui'
import { date, money, qty } from '../lib/format'
import { params, useDebounced, useLoad } from '../lib/hooks'

export const amountWithUnit = (r) => (r.quantity ? (r.unit ? qty(r.quantity, r.unit) : String(r.quantity)) : '')

export default function Expenses() {
  const [form, setForm] = useState(null)
  return (
    <Page title="Expenses" action={<Button icon={Plus} className="w-full sm:w-auto" onClick={() => setForm({})}>Add expense</Button>}>
      <ExpenseList onEdit={setForm} />
      {form && <ExpenseForm expense={form.id ? form : null} onClose={() => setForm(null)} />}
    </Page>
  )
}

export function ExpenseList({ onEdit, kind }) {
  const range = useRange('month')
  const categories = useLoad('expense-categories/')
  const [filters, setFilters] = useState({ search: '', category: '', payment_method: '', kind: kind || '' })
  const search = useDebounced(filters.search)
  const [page, setPage] = useState(1)
  const [photo, setPhoto] = useState(null)
  const { confirm } = useMessages()
  const { from, to } = range.range
  useEffect(() => setPage(1), [from, to, search, filters.category, filters.payment_method, filters.kind])
  const query = useLoad(`expenses/?${params({ from, to, ...filters, search, page })}`)
  const set = (name) => (e) => setFilters({ ...filters, [name]: e.target.value })
  const shown = (categories.data || []).filter((c) => !filters.kind || c.kind === filters.kind)
  const remove = (r) => confirm({
    title: 'Delete this expense?', text: `${r.category_name}, ${money(r.amount)} on ${date(r.date)}.${r.kind === 'stock' ? ` ${amountWithUnit(r)} will also be taken out of your stock.` : ''} A copy stays in transaction history.`,
    path: `expenses/${r.id}/`, done: 'Expense deleted',
  })
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <RangePicker state={range} all />
        <label className="relative w-full sm:w-56"><span className="sr-only">Search expenses</span><Search size={18} aria-hidden className="absolute top-3.5 left-3.5 text-muted" /><input type="search" placeholder="Search" className="field pl-10" value={filters.search} onChange={set('search')} /></label>
        {!kind && <select aria-label="Type" className="field flex-1 basis-36 sm:max-w-48" value={filters.kind} onChange={(e) => setFilters({ ...filters, kind: e.target.value, category: '' })}><option value="">All types</option>{Object.entries(KINDS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>}
        <select aria-label={kind ? 'Ingredient' : 'Category'} className="field flex-1 basis-36 sm:max-w-48" value={filters.category} onChange={set('category')}><option value="">{kind ? 'All ingredients' : 'All categories'}</option>{shown.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
        <select aria-label="Paid by" className="field flex-1 basis-32 sm:max-w-40" value={filters.payment_method} onChange={set('payment_method')}><option value="">Cash and UPI</option><option value="cash">Cash</option><option value="upi">UPI</option></select>
      </div>
      <Loaded query={query}>{(data) => (data.results.length === 0 ? <Empty title={kind ? 'No purchases found' : 'No expenses found'}>{kind ? 'Record what you buy to keep your stock right.' : 'Add one, or try other dates.'}</Empty> : (
        <>
          <p className="num mb-2 text-muted">{data.count} {data.count === 1 ? 'entry' : 'entries'}, <strong className="text-cocoa">{money(data.total_amount)}</strong></p>
          <Records rows={data.results}
            columns={[
              { label: 'Date', cell: (r) => <span className="num whitespace-nowrap">{date(r.date)}</span> },
              { label: 'Category', cell: (r) => <span className="font-semibold">{r.category_name} {r.kind === 'personal' && <Badge>Personal</Badge>}</span> },
              { label: 'Description', cell: (r) => [r.description, r.supplier && `from ${r.supplier}`].filter(Boolean).join(', ') },
              { label: 'Quantity', right: true, cell: amountWithUnit }, { label: 'Paid by', cell: (r) => <Paid by={r.payment_method} /> },
              { label: 'Amount', right: true, cell: (r) => <strong>{money(r.amount)}</strong> },
            ]}
            phone={{ title: (r) => r.category_name, sub: (r) => [date(r.date), amountWithUnit(r), r.description].filter(Boolean).join(', '), side: (r) => money(r.amount), note: (r) => <Paid by={r.payment_method} /> }}
            actions={(r) => <>{r.bill_image && <IconButton label="See bill photo" icon={Image} size={18} onClick={() => setPhoto(r)} />}<IconButton label={`Edit ${r.category_name}`} icon={Pencil} size={18} onClick={() => onEdit(r)} /><IconButton label={`Delete ${r.category_name}`} icon={Trash2} size={18} onClick={() => remove(r)} /></>} />
          <Pager page={page} setPage={setPage} count={data.count} />
        </>
      ))}</Loaded>
      {photo && <Sheet title={`${photo.category_name} bill`} onClose={() => setPhoto(null)}><img src={photo.bill_image} alt={`Bill for ${photo.category_name}`} className="mx-auto max-h-[70dvh] rounded-xl" /></Sheet>}
    </>
  )
}
