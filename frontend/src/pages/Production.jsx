import { ChevronLeft, ChevronRight, Pencil, Plus, Trash2 } from 'lucide-react'
import { useRef, useState } from 'react'
import { Button, Empty, FormSheet, IconButton, Loaded, Notice, Num, Page, Pager, RangePicker, Records, Select, Text, useMessages, useRange } from '../components/ui'
import { addDays, date, longDate, money, newKey, number, qty, today } from '../lib/format'
import { params, useDebounced, useForm, useLoad, useSave } from '../lib/hooks'
import { IngredientRows } from './Products'

const TABS = [['/production', 'Day sheet'], ['/production/batches', 'Batches'], ['/production/wastage', 'Wastage']]
const REASONS = { unsold: 'Unsold, thrown away', spoiled: 'Spoiled', damaged: 'Dropped or damaged', free: 'Given free or tasting', other: 'Other' }

export function DayPicker({ day, setDay }) {
  return (
    <div className="flex items-center gap-1">
      <IconButton label="Day before" icon={ChevronLeft} onClick={() => setDay(addDays(day, -1))} />
      <input aria-label="Day" type="date" className="field w-auto flex-1 font-semibold sm:flex-none" max={today()} value={day} onChange={(e) => e.target.value && setDay(e.target.value)} />
      <IconButton label="Next day" icon={ChevronRight} disabled={day >= today()} onClick={() => setDay(addDays(day, 1))} />
    </div>
  )
}
const Buttons = ({ onMake, onWaste }) => <div className="flex w-full flex-wrap gap-2 sm:w-auto"><Button className="flex-1 px-3" onClick={onMake}>Record production</Button><Button look="soft" className="flex-1 px-3" onClick={onWaste}>Record wastage</Button></div>

export function DaySheet() {
  const [day, setDay] = useState(today())
  const [make, setMake] = useState(false)
  const [waste, setWaste] = useState(null)
  const query = useLoad(`production/day/?date=${day}`)
  return (
    <Page title="Production" tabs={TABS} action={<Buttons onMake={() => setMake(true)} onWaste={() => setWaste({})} />}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2"><h2 className="text-lg font-bold">{longDate(day)}</h2><DayPicker day={day} setDay={setDay} /></div>
      <Loaded query={query}>{({ rows }) => (rows.length === 0 ? <Empty title="Nothing recorded for this day">Record what you cook, and sold and unsold quantities fill in by themselves.</Empty> : (
        <div className="space-y-4">
          <Records rows={rows}
            columns={[
              { label: 'Product', cell: (r) => <span className="font-semibold">{r.product_name}</span> }, { label: 'From before', right: true, cell: (r) => number(r.opening + r.corrected) },
              { label: 'Prepared', right: true, cell: (r) => number(r.prepared) }, { label: 'Sold', right: true, cell: (r) => number(r.sold) }, { label: 'Wasted', right: true, cell: (r) => number(r.wasted) },
              { label: 'Unsold', right: true, cell: (r) => <strong className={r.unsold < 0 ? 'text-bad' : ''}>{qty(r.unsold, r.unit)}</strong> },
              { label: 'Production cost', right: true, cell: (r) => money(r.production_cost) }, { label: 'Money lost', right: true, cell: (r) => money(r.wastage_cost) },
            ]}
            phone={{
              title: (r) => r.product_name, side: (r) => <span className={r.unsold < 0 ? 'text-bad' : ''}>{number(r.unsold)} left</span>,
              sub: (r) => <span className="num">{r.opening + r.corrected !== 0 && `From before ${number(r.opening + r.corrected)}, `}made {number(r.prepared)}, sold {number(r.sold)}, wasted {number(r.wasted)}<br />Cost {money(r.production_cost)}{r.wastage_cost > 0 && `, lost ${money(r.wastage_cost)}`}</span>,
            }}
            actions={(r) => r.unsold > 0 && <Button small look="plain" onClick={() => setWaste({ product: r.product })}>Waste</Button>} />
          {rows.some((r) => r.unsold < 0) && <Notice>A minus number means more was sold than recorded as made. Record the missing production.</Notice>}
          <p className="text-muted">Unsold items carry over to the next day. They count as a loss only when you record them as wastage.</p>
        </div>
      ))}</Loaded>
      {make && <BatchForm day={day} onClose={() => setMake(false)} />}
      {waste && <WastageForm day={day} product={waste.product} onClose={() => setWaste(null)} />}
    </Page>
  )
}

export function Batches() {
  const range = useRange('month')
  const [page, setPage] = useState(1)
  const [form, setForm] = useState(null)
  const { confirm } = useMessages()
  const query = useLoad(`production/?${params({ ...range.range, page })}`)
  const used = (r) => r.used.map((u) => `${u.ingredient_name} ${qty(u.quantity, u.unit)}`).join(', ') || r.note
  return (
    <Page title="Production" tabs={TABS} action={<Button icon={Plus} className="w-full sm:w-auto" onClick={() => setForm({})}>Record production</Button>}>
      <div className="mb-4"><RangePicker state={range} all /></div>
      <Loaded query={query}>{(data) => (data.results.length === 0 ? <Empty title="No production in these dates" /> : (
        <>
          <Records rows={data.results}
            columns={[
              { label: 'Date', cell: (r) => <span className="num">{date(r.date)}</span> }, { label: 'Product', cell: (r) => <span className="font-semibold">{r.product_name}</span> }, { label: 'Ingredients used', cell: used },
              { label: 'Prepared', right: true, cell: (r) => qty(r.quantity, r.unit) }, { label: 'Cost', right: true, cell: (r) => <strong>{money(r.total_cost)}</strong> }, { label: 'Cost each', right: true, cell: (r) => money(r.unit_cost) },
            ]}
            phone={{ title: (r) => r.product_name, sub: (r) => <>{date(r.date)}, {money(r.unit_cost)} per {r.unit}<br />{used(r)}</>, side: (r) => qty(r.quantity, r.unit), note: (r) => money(r.total_cost) }}
            actions={(r) => <><IconButton label={`Edit ${r.product_name} batch`} icon={Pencil} size={18} onClick={() => setForm(r)} /><IconButton label={`Delete ${r.product_name} batch`} icon={Trash2} size={18}
              onClick={() => confirm({ title: 'Delete this batch?', text: `${qty(r.quantity, r.unit)} of ${r.product_name} leaves your product stock, and its ingredients go back to inventory.`, path: `production/${r.id}/`, done: 'Batch deleted' })} /></>} />
          <Pager page={page} setPage={setPage} count={data.count} />
        </>
      ))}</Loaded>
      {form && <BatchForm batch={form.id ? form : null} day={today()} onClose={() => setForm(null)} />}
    </Page>
  )
}

function BatchForm({ batch, day, onClose }) {
  const products = useLoad('products/')
  const ingredients = useLoad('ingredients/')
  const save = useSave()
  const key = useRef(newKey())
  const { toast } = useMessages()
  const { values, set, bind } = useForm(batch ? { product: batch.product, date: batch.date, quantity: batch.quantity, note: batch.note, typed_cost: batch.total_cost } : { product: '', date: day, quantity: '', note: '', typed_cost: '' })
  const [rows, setRows] = useState(batch?.used.length ? batch.used.map((u) => ({ ingredient: u.ingredient, quantity: u.quantity })) : null) // null = follow the recipe
  const wanted = useDebounced(`${values.product}|${values.quantity}`, 250)
  const [pid, amount] = wanted.split('|')
  const preview = useLoad(pid && amount > 0 ? `production/preview/?product=${pid}&quantity=${amount}` : null)
  const plan = pid && amount > 0 ? preview.data : null
  const chosen = (products.data || []).find((p) => p.id === Number(values.product))
  const list = ingredients.data || []
  const shown = rows ?? plan?.lines ?? []
  const back = Object.fromEntries((batch?.used || []).map((u) => [u.ingredient, u.quantity]))
  const usesIngredients = rows ? rows.length > 0 : plan?.has_recipe
  const filled = shown.filter((r) => r.ingredient && Number(r.quantity) > 0)
  const priceOf = (i) => i.average_cost || i.purchase_price
  const known = filled.map((r) => ({ ...r, item: list.find((i) => i.id === Number(r.ingredient)) })).filter((r) => r.item)
  const cost = known.reduce((sum, r) => sum + priceOf(r.item) * r.quantity, 0)
  const short = known.filter((r) => r.item.current_stock + (back[r.item.id] || 0) < Number(r.quantity))
  const free = known.filter((r) => !(priceOf(r.item) > 0))
  const fields = save.error?.fields || {}

  const submit = () => save.run(batch ? `production/${batch.id}/` : 'production/', {
    method: batch ? 'PATCH' : 'POST',
    body: {
      product: values.product, date: values.date, quantity: values.quantity, note: values.note, allow_shortage: true,
      ingredients: usesIngredients ? filled.map(({ ingredient, quantity }) => ({ ingredient, quantity })) : [],
      typed_cost: usesIngredients || values.typed_cost === '' ? null : values.typed_cost, ...(batch ? {} : { client_key: key.current }),
    },
  }, () => { toast('Production saved'); onClose() })

  return (
    <FormSheet title={batch ? 'Edit batch' : 'Record production'} onClose={onClose} onSubmit={submit} save={save} action={short.length ? 'Save anyway' : 'Save production'}>
      <Select label="Product" value={values.product} onChange={(e) => { set('product', Number(e.target.value)); setRows(null) }} error={fields.product && 'Choose a product.'}>
        <option value="" disabled>Choose</option>{(products.data || []).filter((p) => p.is_active || p.id === batch?.product).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </Select>
      <div className="grid grid-cols-2 gap-3">
        <Num label="Quantity made" suffix={chosen?.unit} {...bind('quantity')} error={fields.quantity} />
        <Text label="Date" type="date" max={today()} {...bind('date')} error={fields.date} />
      </div>
      {plan && (usesIngredients ? (
        <>
          <IngredientRows rows={shown} onChange={setRows} list={list} />
          <p className="num rounded-xl bg-beige px-4 py-3">Costs <strong>{money(cost)}</strong>, or <strong>{money(cost / values.quantity)}</strong> per {chosen?.unit}. Change a quantity if you used more or less than the recipe.</p>
          {short.length > 0 && <Notice>Not enough recorded stock: {short.map((r) => `${r.item.name} (${qty(r.item.current_stock + (back[r.item.id] || 0), r.item.unit)} in stock)`).join(', ')}. If you did buy more, record the purchase.</Notice>}
          {free.length > 0 && <Notice>No price known for {free.map((r) => r.item.name).join(', ')}, so this cost will be too low. Record the purchase first.</Notice>}
        </>
      ) : (
        <div className="space-y-2">
          <Num label="Total cost of this batch" prefix="₹" placeholder={plan.total_cost > 0 ? String(plan.total_cost) : ''} {...bind('typed_cost')} hint={plan.total_cost > 0 ? `Leave empty to use ${money(plan.total_cost)}, from the production cost.` : 'Type what the batch cost, so profit is right.'} />
          <Button small look="plain" icon={Plus} onClick={() => setRows([{ ingredient: '', quantity: '' }])}>List the ingredients instead</Button>
        </div>
      ))}
      <Text label="Note (optional)" maxLength={255} {...bind('note')} />
    </FormSheet>
  )
}

export function WastageList() {
  const range = useRange('month')
  const [page, setPage] = useState(1)
  const [form, setForm] = useState(null)
  const { confirm } = useMessages()
  const query = useLoad(`wastage/?${params({ ...range.range, page })}`)
  return (
    <Page title="Production" tabs={TABS} action={<Button icon={Plus} className="w-full sm:w-auto" onClick={() => setForm({})}>Record wastage</Button>}>
      <div className="mb-4"><RangePicker state={range} all /></div>
      <Loaded query={query}>{(data) => (data.results.length === 0 ? <Empty title="No product wastage in these dates">Spoiled ingredients are recorded in Inventory, under Usage.</Empty> : (
        <>
          <Records rows={data.results}
            columns={[
              { label: 'Date', cell: (r) => <span className="num">{date(r.date)}</span> }, { label: 'Product', cell: (r) => <span className="font-semibold">{r.product_name}</span> },
              { label: 'Reason', cell: (r) => [REASONS[r.reason], r.note].filter(Boolean).join(', ') }, { label: 'Quantity', right: true, cell: (r) => qty(r.quantity, r.unit) }, { label: 'Money lost', right: true, cell: (r) => <strong>{money(r.cost)}</strong> },
            ]}
            phone={{ title: (r) => r.product_name, sub: (r) => `${date(r.date)}, ${REASONS[r.reason]}`, side: (r) => money(r.cost), note: (r) => qty(r.quantity, r.unit) }}
            actions={(r) => <><IconButton label="Edit wastage" icon={Pencil} size={18} onClick={() => setForm(r)} /><IconButton label="Delete wastage" icon={Trash2} size={18} onClick={() => confirm({ title: 'Delete this wastage?', text: `${qty(r.quantity, r.unit)} of ${r.product_name} goes back to stock.`, path: `wastage/${r.id}/`, done: 'Wastage deleted' })} /></>} />
          <Pager page={page} setPage={setPage} count={data.count} />
        </>
      ))}</Loaded>
      {form && <WastageForm wastage={form.id ? form : null} day={today()} onClose={() => setForm(null)} />}
    </Page>
  )
}
function WastageForm({ wastage, day, product, onClose }) {
  const products = useLoad('products/')
  const save = useSave()
  const key = useRef(newKey())
  const { toast } = useMessages()
  const { values, set, bind } = useForm(wastage || { product: product || '', date: day, quantity: '', reason: 'unsold', note: '' })
  const chosen = (products.data || []).find((p) => p.id === Number(values.product))
  const fields = save.error?.fields || {}
  const each = wastage?.product === chosen?.id ? wastage?.unit_cost : chosen && (chosen.average_cost || chosen.production_cost)
  const body = { product: values.product, date: values.date, quantity: values.quantity, reason: values.reason, note: values.note }
  return (
    <FormSheet title={wastage ? 'Edit wastage' : 'Record wastage'} onClose={onClose} save={save} action="Save wastage"
      onSubmit={() => save.run(wastage ? `wastage/${wastage.id}/` : 'wastage/', { method: wastage ? 'PATCH' : 'POST', body: wastage ? body : { ...body, client_key: key.current } }, () => { toast('Wastage saved'); onClose() })}>
      <Select label="Product" value={values.product} onChange={(e) => set('product', Number(e.target.value))} error={fields.product && 'Choose a product.'} hint={chosen && `${qty(chosen.available_quantity, chosen.unit)} in stock`}>
        <option value="" disabled>Choose</option>{(products.data || []).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </Select>
      <Num label="Quantity wasted" suffix={chosen?.unit} {...bind('quantity')} error={fields.quantity} hint={each > 0 && values.quantity > 0 ? `${money(each * values.quantity)} lost` : null} />
      <Select label="Reason" {...bind('reason')}>{Object.entries(REASONS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>
      <Text label="Date" type="date" max={today()} {...bind('date')} error={fields.date} />
      <Text label="Note (optional)" maxLength={255} {...bind('note')} />
    </FormSheet>
  )
}
