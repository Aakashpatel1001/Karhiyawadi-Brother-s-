import { Ban, History, Pencil, Search, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  Badge, Button, Choice, Empty, IconButton, Loaded, Notice, Num, Page, Pager, Paid, PayChoice, RangePicker, Records, Sheet, Stepper, Text, useMessages, useRange,
} from '../components/ui'
import { dateTime, isoDay, METHODS, money, newKey, number, qty, time, today } from '../lib/format'
import { params, useDebounced, useDraft, useLoad, useSave } from '../lib/hooks'

const TABS = [['/sales', 'New bill'], ['/sales/history', 'Sales history']]
const EMPTY = { lines: {}, discount: '', discountIn: 'rupee', payment: '', note: '', date: '' }
const stepFor = (unit) => (['kg', 'litre'].includes(unit) ? 0.25 : 1)
const paise = (n) => Math.round(n * 100) / 100

export function NewSale() {
  const [bill, setBill] = useDraft('kb-bill', EMPTY)
  const key = useRef(newKey())
  const { toast } = useMessages()
  const done = (sale) => {
    key.current = newKey()
    setBill(EMPTY)
    toast(`${sale.bill_number} saved, ${money(sale.total)} by ${METHODS[sale.payment_method]}`)
  }
  return (
    <Page title="Sales" tabs={TABS}>
      <Till bill={bill} setBill={setBill} action="Save bill" keepPrices={{}} onDone={done}
        send={(body) => ['sales/', { body: { ...body, client_key: key.current } }]} />
    </Page>
  )
}

export function EditSale() {
  const { id } = useParams()
  const query = useLoad(`sales/${id}/`)
  return (
    <Page title={query.data ? `Edit ${query.data.bill_number}` : 'Edit bill'}>
      <Loaded query={query}>{(sale) => (sale.status === 'cancelled'
        ? <Notice>This bill is cancelled, so it can't be edited. <Link to="/sales/history" className="font-semibold underline">Back to sales history</Link></Notice>
        : <Editor key={sale.id} sale={sale} />)}</Loaded>
    </Page>
  )
}
function Editor({ sale }) {
  const go = useNavigate()
  const { toast } = useMessages()
  const [bill, setBill] = useState({
    ...EMPTY, lines: Object.fromEntries(sale.items.map((i) => [i.product, i.quantity])), discount: sale.discount || '', payment: sale.payment_method, note: sale.note, date: sale.business_date,
  })
  const send = (body) => {
    // Keep the original time unless the day was changed.
    const sold_at = bill.date === sale.business_date ? sale.sold_at : `${bill.date}T12:00:00+05:30`
    return [`sales/${sale.id}/`, { method: 'PUT', body: { ...body, sold_at } }]
  }
  return <Till bill={bill} setBill={setBill} send={send} action="Save changes" oldItems={sale.items}
    keepPrices={Object.fromEntries(sale.items.map((i) => [i.product, i.unit_price]))} onDone={() => { toast(`${sale.bill_number} updated`); go('/sales/history') }} />
}

/** Product cards on the left, the bill on the right. On a phone the bill opens from the bar at the bottom. */
function Till({ bill, setBill, send, action, keepPrices, oldItems = [], onDone }) {
  const query = useLoad('products/')
  const [open, setOpen] = useState(false)
  return (
    <Loaded query={query}>{(all) => {
      const missing = oldItems.filter((i) => !all.some((p) => p.id === i.product)).map((i) => ({ id: i.product, name: i.product_name, unit: i.unit, category_name: 'On this bill', available_quantity: 0, is_active: true, selling_price: i.unit_price }))
      const products = [...all.filter((p) => p.is_active || keepPrices[p.id]), ...missing].map((p) => ({ ...p, price: keepPrices[p.id] ?? p.selling_price }))
      const lines = products.filter((p) => p.id in bill.lines).map((p) => ({ ...p, qty: bill.lines[p.id], total: paise(p.price * (Number(bill.lines[p.id]) || 0)) }))
      const set = (id, value) => setBill((b) => {
        const next = { ...b.lines }
        if (value === 0) delete next[id]
        else next[id] = value
        return { ...b, lines: next }
      })
      const subtotal = paise(lines.reduce((sum, l) => sum + l.total, 0))
      const typed = Number(bill.discount) || 0
      const discount = bill.discountIn === 'percent' ? paise((subtotal * typed) / 100) : typed
      const total = paise(subtotal - discount)
      const count = lines.reduce((sum, l) => sum + (Number(l.qty) || 0), 0)
      const groups = [...new Set(products.map((p) => p.category_name))]
      const panel = <Bill {...{ bill, setBill, lines, set, subtotal, discount, total, send, action, onDone: (s) => { setOpen(false); onDone(s) } }} />
      if (!products.length) return <Empty title="No products to sell" action={<Link className="font-semibold text-carrot-deep underline" to="/products">Open products</Link>}>Add a product or turn one on first.</Empty>
      return (
        <div className="grid items-start gap-6 md:grid-cols-[1fr_20rem] lg:grid-cols-[1fr_22rem]">
          <div className="space-y-6">
            {groups.map((group) => (
              <section key={group}>
                <h2 className="mb-2 text-lg font-bold">{group}</h2>
                <ul className="grid grid-cols-2 gap-3 xl:grid-cols-3">
                  {products.filter((p) => p.category_name === group).map((p) => <ProductCard key={p.id} product={p} value={bill.lines[p.id]} set={(v) => set(p.id, v)} />)}
                </ul>
              </section>
            ))}
          </div>
          <aside aria-label="Bill" className="sticky top-6 hidden max-h-[calc(100dvh-3rem)] overflow-y-auto md:block"><h2 className="mb-2 text-lg font-bold">Bill</h2>{panel}</aside>
          {lines.length > 0 && (
            <button type="button" onClick={() => setOpen(true)} className="sheet fixed inset-x-3 bottom-[calc(4.25rem+env(safe-area-inset-bottom))] z-10 flex min-h-14 items-center justify-between rounded-2xl bg-carrot-deep px-5 text-lg font-bold text-white shadow-lg md:hidden">
              <span className="num">{number(count)} {count === 1 ? 'item' : 'items'}, {money(total)}</span><span>View bill</span>
            </button>
          )}
          {open && <Sheet title="Bill" onClose={() => setOpen(false)}>{panel}</Sheet>}
        </div>
      )
    }}</Loaded>
  )
}

function ProductCard({ product: p, value, set }) {
  const step = stepFor(p.unit)
  const picked = value !== undefined
  if (!(p.price > 0)) {
    return (
      <li className="flex flex-col justify-between rounded-2xl border border-dashed border-[#cdb28d] p-3.5">
        <p className="leading-snug font-semibold">{p.name}</p>
        <Link to="/settings/prices" className="mt-2 py-1 font-semibold text-carrot-deep underline underline-offset-4">Set price</Link>
      </li>
    )
  }
  return (
    <li className={`flex flex-col overflow-hidden rounded-2xl border-2 bg-beige ${picked ? 'border-carrot' : 'border-transparent'}`}>
      <button type="button" aria-label={`Add ${p.name}, ${money(p.price)}`} onClick={() => set(Math.round(((Number(value) || 0) + (picked ? step : 1)) * 1000) / 1000)}
        className="flex min-h-28 flex-1 flex-col justify-between p-3.5 text-left hover:bg-[#ecd9bd] active:bg-[#e6cfad]">
        {p.image && <img src={p.image} alt="" className="mb-2 h-20 w-full rounded-lg object-cover" />}
        <span className="leading-snug font-semibold">{p.name}</span>
        <span className="mt-2 flex flex-wrap items-baseline justify-between gap-x-2">
          <span className="num text-xl font-bold">{money(p.price)}</span>
          <span className="num text-sm text-muted">{p.available_quantity > 0 ? `${number(p.available_quantity)} left` : 'None recorded'}</span>
        </span>
      </button>
      {picked && <div className="flex justify-center border-t border-line bg-paper py-1.5"><Stepper label={p.name} value={value} step={step} onChange={set} /></div>}
    </li>
  )
}

function Bill({ bill, setBill, lines, set, subtotal, discount, total, send, action, onDone }) {
  const save = useSave()
  const [more, setMore] = useState(!!(bill.discount || bill.note || (bill.date && bill.date !== today())))
  const change = (name, value) => setBill((b) => ({ ...b, [name]: value }))
  if (!lines.length) return <Empty title="No items yet">Tap a product to add it.</Empty>
  const bad = lines.some((l) => !(Number(l.qty) > 0))
  const short = lines.filter((l) => l.available_quantity < Number(l.qty))
  const submit = () => {
    const body = { items: lines.map((l) => ({ product: l.id, quantity: Number(l.qty) })), discount, payment_method: bill.payment, note: bill.note }
    if (bill.date && bill.date !== today()) body.sold_at = `${bill.date}T12:00:00+05:30`
    const [path, options] = send(body)
    save.run(path, options, onDone)
  }
  return (
    <div className="space-y-4">
      <div className="receipt rounded-t-xl px-4 pt-3">
        <ul className="divide-y divide-line">
          {lines.map((l) => (
            <li key={l.id} className="py-2.5">
              <div className="flex items-start justify-between gap-2"><span className="font-semibold">{l.name}</span><span className="num font-bold">{money(l.total)}</span></div>
              <div className="mt-1 flex items-center justify-between"><span className="num text-muted">{money(l.price)} per {l.unit}</span>
                <span className="flex items-center"><Stepper label={l.name} value={l.qty} step={stepFor(l.unit)} onChange={(v) => set(l.id, v)} /><IconButton label={`Remove ${l.name}`} icon={Trash2} size={18} onClick={() => set(l.id, 0)} /></span></div>
            </li>
          ))}
        </ul>
        {discount > 0 && <div className="num border-t border-line pt-2"><div className="flex justify-between"><span>Subtotal</span><span>{money(subtotal)}</span></div><div className="flex justify-between"><span>Discount</span><span>{money(-discount)}</span></div></div>}
        <div className="mt-2 flex items-baseline justify-between border-t-2 border-cocoa pt-2"><span className="text-lg font-bold">Total</span><span className="num text-3xl font-extrabold">{money(total)}</span></div>
      </div>

      {more ? (
        <div className="space-y-3">
          <div className="grid grid-cols-[1fr_8rem] items-end gap-2">
            <Num label="Discount" value={bill.discount} onChange={(e) => change('discount', e.target.value)} error={total < 0 ? 'Discount is more than the bill.' : null} />
            <div className={total < 0 ? 'mb-7' : ''}><Choice options={[['rupee', '₹'], ['percent', '%']]} value={bill.discountIn} onChange={(v) => change('discountIn', v)} /></div>
          </div>
          <Text label="Sale date" type="date" max={today()} value={bill.date || today()} onChange={(e) => change('date', e.target.value)} />
          <Text label="Note" value={bill.note} maxLength={255} onChange={(e) => change('note', e.target.value)} />
        </div>
      ) : <Button small look="plain" onClick={() => setMore(true)}>Add discount, date or note</Button>}

      <PayChoice big value={bill.payment} onChange={(v) => change('payment', v)} />
      {short.length > 0 && <p className="text-[0.9375rem] text-muted">Not enough recorded stock for {short.map((l) => l.name).join(', ')}. You can still sell; record the production later.</p>}
      {save.error && <Notice tone="bad">{save.error.message}</Notice>}
      <Button className="w-full text-lg" busy={save.busy} disabled={!bill.payment || bad || total < 0} onClick={submit}>
        {bad ? 'Check the quantity' : bill.payment ? `${action}, ${money(total)}` : 'Choose cash or UPI'}
      </Button>
    </div>
  )
}

/* ---------- History ---------- */

export function SalesHistory() {
  const range = useRange('today')
  const [filters, setFilters] = useState({ search: '', payment_method: '', status: '' })
  const search = useDebounced(filters.search)
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState(null)
  const go = useNavigate()
  const { confirm } = useMessages()
  const { from, to } = range.range
  useEffect(() => setPage(1), [from, to, search, filters.payment_method, filters.status])
  const query = useLoad(`sales/?${params({ from, to, ...filters, search, page })}`)
  const set = (name) => (e) => setFilters({ ...filters, [name]: e.target.value })
  const cancel = (sale) => confirm({
    title: `Cancel ${sale.bill_number}?`, text: `${money(sale.total)} will be taken out of your sales and the items go back to stock. The bill stays in history as cancelled.`,
    action: 'Cancel this bill', reason: 'Reason (optional)', path: `sales/${sale.id}/cancel/`, method: 'POST', done: `${sale.bill_number} cancelled`, onDone: () => setOpen(null),
  })
  const items = (r) => r.items.map((i) => `${number(i.quantity)} ${i.product_name}`).join(', ')
  const when = (r) => (isoDay(r.sold_at) === today() ? time(r.sold_at) : dateTime(r.sold_at))
  return (
    <Page title="Sales" tabs={TABS}>
      <div className="mb-4 flex flex-wrap gap-2">
        <RangePicker state={range} all />
        <label className="relative w-full sm:w-64"><span className="sr-only">Search bills</span><Search size={18} aria-hidden className="absolute top-3.5 left-3.5 text-muted" /><input type="search" placeholder="Bill number or product" className="field pl-10" value={filters.search} onChange={set('search')} /></label>
        <select aria-label="Paid by" className="field flex-1 sm:w-36 sm:flex-none" value={filters.payment_method} onChange={set('payment_method')}><option value="">Cash and UPI</option><option value="cash">Cash</option><option value="upi">UPI</option></select>
        <select aria-label="Status" className="field flex-1 sm:w-36 sm:flex-none" value={filters.status} onChange={set('status')}><option value="">All bills</option><option value="active">Active</option><option value="cancelled">Cancelled</option></select>
      </div>
      <Loaded query={query}>{(data) => (data.results.length === 0 ? <Empty title="No bills found">Try other dates, or make a new bill.</Empty> : (
        <>
          <Records rows={data.results} onOpen={setOpen} dim={(r) => r.status === 'cancelled'}
            columns={[
              { label: 'Bill', cell: (r) => <button type="button" className="font-semibold whitespace-nowrap underline decoration-line underline-offset-4" onClick={() => setOpen(r)}>{r.bill_number}</button> },
              { label: 'Time', cell: (r) => <span className="num whitespace-nowrap">{when(r)}</span> }, { label: 'Items', cell: items },
              { label: 'Paid by', cell: (r) => <Paid by={r.payment_method} /> },
              { label: 'Total', right: true, cell: (r) => (r.status === 'cancelled' ? <Badge tone="bad">Cancelled</Badge> : <strong>{money(r.total)}</strong>) },
            ]}
            phone={{ title: items, sub: (r) => `${r.bill_number}, ${when(r)}`, side: (r) => (r.status === 'cancelled' ? <Badge tone="bad">Cancelled</Badge> : money(r.total)), note: (r) => <Paid by={r.payment_method} /> }}
            actions={(r) => r.status === 'active' && <><IconButton label={`Edit ${r.bill_number}`} icon={Pencil} size={18} onClick={() => go(`/sales/edit/${r.id}`)} /><IconButton label={`Cancel ${r.bill_number}`} icon={Ban} size={18} onClick={() => cancel(r)} /></>} />
          <Pager page={page} setPage={setPage} count={data.count} />
        </>
      ))}</Loaded>
      {open && <SaleDetail sale={open} onClose={() => setOpen(null)} onCancel={() => cancel(open)} onEdit={() => go(`/sales/edit/${open.id}`)} />}
    </Page>
  )
}

function SaleDetail({ sale, onClose, onEdit, onCancel }) {
  const history = useLoad(`sales/${sale.id}/history/`)
  return (
    <Sheet title={sale.bill_number} onClose={onClose}>
      <p className="text-muted">{dateTime(sale.sold_at)}, paid by {METHODS[sale.payment_method]}</p>
      {sale.status === 'cancelled' && <div className="mt-3"><Notice tone="bad">Cancelled{sale.cancel_reason ? `: ${sale.cancel_reason}` : ''}. Not counted in sales.</Notice></div>}
      <div className="receipt mt-3 rounded-t-xl px-4 pt-2">
        {sale.items.map((i) => <div key={i.id} className="flex justify-between gap-3 py-1.5"><span>{i.product_name}<span className="num block text-sm text-muted">{qty(i.quantity, i.unit)} × {money(i.unit_price)}</span></span><span className="num font-semibold">{money(i.line_total)}</span></div>)}
        {sale.discount > 0 && <div className="num flex justify-between border-t border-line py-1.5"><span>Discount</span><span>{money(-sale.discount)}</span></div>}
        <div className="num flex justify-between border-t-2 border-cocoa pt-2 text-xl font-bold"><span>Total</span><span>{money(sale.total)}</span></div>
      </div>
      {sale.note && <p className="mt-3">Note: {sale.note}</p>}
      {sale.status === 'active' && <div className="mt-4 flex flex-wrap gap-2"><Button look="soft" icon={Pencil} onClick={onEdit}>Edit</Button><Button look="soft" icon={Ban} onClick={onCancel}>Cancel bill</Button></div>}
      <h3 className="mt-6 mb-1 flex items-center gap-2 font-bold"><History size={18} aria-hidden />What happened to this bill</h3>
      <Loaded query={history}>{(rows) => (
        <ul className="divide-y divide-line">{rows.map((h) => (
          <li key={h.id} className="py-2"><span className="font-semibold capitalize">{h.action}</span> <span className="text-muted">by {h.user || 'unknown'}, {dateTime(h.created_at)}</span>
            {h.action === 'edited' && h.changes.before?.total !== undefined && <span className="num block">Total changed from {money(h.changes.before.total)} to {money(h.changes.after.total)}</span>}</li>
        ))}</ul>
      )}</Loaded>
    </Sheet>
  )
}
