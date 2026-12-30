import { Pencil, Plus, ShoppingCart, Trash2 } from 'lucide-react'
import { useRef, useState } from 'react'
import { ExpenseForm } from '../components/ExpenseForm'
import { Badge, Button, Empty, FormSheet, IconButton, Loaded, Notice, Num, Page, Pager, RangePicker, Records, Select, Text, Toggle, useMessages, useRange } from '../components/ui'
import { date, money, newKey, qty, smallUnit, today, UNITS } from '../lib/format'
import { params, useForm, useLoad, useSave } from '../lib/hooks'
import { ExpenseList } from './Expenses'

const TABS = [['/inventory', 'Stock'], ['/inventory/purchases', 'Purchases'], ['/inventory/usage', 'Usage']]

export function Stock() {
  const query = useLoad('ingredients/')
  const [form, setForm] = useState(null)
  const [buy, setBuy] = useState(null)
  const { confirm } = useMessages()
  return (
    <Page title="Inventory" tabs={TABS} action={<div className="flex w-full flex-wrap gap-2 sm:w-auto"><Button className="flex-1 px-3" onClick={() => setBuy({})}>Record purchase</Button><Button look="soft" className="flex-1 px-3" onClick={() => setForm({})}>New ingredient</Button></div>}>
      <Loaded query={query}>{(rows) => {
        const low = rows.filter((r) => r.is_low)
        const value = rows.reduce((sum, r) => sum + Math.max(r.current_stock, 0) * (r.average_cost || r.purchase_price), 0)
        const status = (r) => (!r.is_active ? <Badge>Inactive</Badge> : r.current_stock < 0 ? <Badge tone="bad">Check stock</Badge> : r.is_low ? <Badge tone="bad">Low</Badge> : null)
        return (
          <div className="space-y-4">
            {low.length > 0 && <Notice><strong>Time to buy:</strong> {low.map((r) => `${r.name} (${qty(r.current_stock, r.unit)} left)`).join(', ')}</Notice>}
            <p>Ingredients in stock are worth <strong className="num">{money(value)}</strong>.</p>
            <Records rows={rows} dim={(r) => !r.is_active}
              columns={[
                { label: 'Ingredient', cell: (r) => <span className="font-semibold">{r.name} {status(r)}</span> },
                { label: 'Opening', right: true, cell: (r) => qty(r.opening_stock, r.unit) }, { label: 'Purchased', right: true, cell: (r) => qty(r.purchased, r.unit) },
                { label: 'Used', right: true, cell: (r) => qty(r.used, r.unit) }, { label: 'Remaining', right: true, cell: (r) => <strong>{qty(r.current_stock, r.unit)}</strong> },
                { label: 'Price', right: true, cell: (r) => (r.purchase_price > 0 ? money(r.purchase_price) : '–') }, { label: 'Minimum', right: true, cell: (r) => (r.minimum_stock > 0 ? qty(r.minimum_stock, r.unit) : '–') },
              ]}
              phone={{
                title: (r) => <>{r.name} {status(r)}</>, side: (r) => qty(r.current_stock, r.unit),
                sub: (r) => <span className="num">Opening {qty(r.opening_stock, r.unit)}, bought {qty(r.purchased, r.unit)}, used {qty(r.used, r.unit)}{r.purchase_price > 0 && <><br />{money(r.purchase_price)} per {r.unit}</>}{r.minimum_stock > 0 && `, alert at ${qty(r.minimum_stock, r.unit)}`}</span>,
              }}
              actions={(r) => <><IconButton label={`Buy ${r.name}`} icon={ShoppingCart} size={18} onClick={() => setBuy({ ingredient: r.id })} /><IconButton label={`Edit ${r.name}`} icon={Pencil} size={18} onClick={() => setForm(r)} /><IconButton label={`Delete ${r.name}`} icon={Trash2} size={18}
                onClick={() => confirm({ title: `Delete ${r.name}?`, text: 'This only works if it has no purchases, usage or recipes. Otherwise turn it off instead.', path: `ingredients/${r.id}/`, done: `${r.name} deleted` })} /></>} />
          </div>
        )
      }}</Loaded>
      {form && <IngredientForm ingredient={form.id ? form : null} onClose={() => setForm(null)} />}
      {buy && <ExpenseForm stockOnly ingredient={buy.ingredient} onClose={() => setBuy(null)} />}
    </Page>
  )
}

function IngredientForm({ ingredient, onClose }) {
  const save = useSave()
  const { toast } = useMessages()
  const { values, set, bind } = useForm(ingredient || { name: '', unit: 'kg', opening_stock: '', purchase_price: '', minimum_stock: '', is_active: true })
  const fields = save.error?.fields || {}
  const submit = () => save.run(ingredient ? `ingredients/${ingredient.id}/` : 'ingredients/', {
    method: ingredient ? 'PATCH' : 'POST',
    body: { name: values.name, unit: values.unit, is_active: values.is_active, opening_stock: values.opening_stock || 0, purchase_price: values.purchase_price || 0, minimum_stock: values.minimum_stock || 0 },
  }, (r) => { toast(`${r.name} saved`); onClose() })
  return (
    <FormSheet title={ingredient ? `Edit ${ingredient.name}` : 'New ingredient'} onClose={onClose} onSubmit={submit} save={save} action={ingredient ? 'Save changes' : 'Add ingredient'}>
      <div className="grid grid-cols-2 gap-3">
        <Text label="Name" className="col-span-2" maxLength={100} {...bind('name')} error={fields.name} />
        <Select label="Measured in" {...bind('unit')} error={fields.unit}>{[...new Set([values.unit, ...UNITS])].map((u) => <option key={u}>{u}</option>)}</Select>
        <Num label={`Price per ${values.unit}`} prefix="₹" {...bind('purchase_price')} error={fields.purchase_price} />
        <Num label="Opening stock" suffix={values.unit} {...bind('opening_stock')} error={fields.opening_stock} />
        <Num label="Alert me at" suffix={values.unit} {...bind('minimum_stock')} error={fields.minimum_stock} />
      </div>
      <p className="text-[0.9375rem] text-muted">Opening stock is what you had before you started using this app. The price updates by itself when you record a purchase.</p>
      <Toggle label="Active" hint="Turn off if you no longer use it." checked={values.is_active} onChange={(v) => set('is_active', v)} />
    </FormSheet>
  )
}

export function Purchases() {
  const [form, setForm] = useState(null)
  return (
    <Page title="Inventory" tabs={TABS} action={<Button icon={ShoppingCart} className="w-full sm:w-auto" onClick={() => setForm({})}>Record purchase</Button>}>
      <ExpenseList kind="stock" onEdit={setForm} />
      {form && <ExpenseForm stockOnly expense={form.id ? form : null} onClose={() => setForm(null)} />}
    </Page>
  )
}

const REASONS = {
  spoiled: ['Spoiled or thrown away', 'Counted as wastage in your profit.'], samples: ['Samples or own use', 'Counted as a running cost in your profit.'],
  cooking: ['Cooking without a recipe', "Only the stock goes down. The cost comes from the product's production cost."],
  correction: ['Stock count correction', 'Only the stock changes, not your profit. Use a minus number to add stock back.'],
}
export function IngredientUsage() {
  const range = useRange('month')
  const [page, setPage] = useState(1)
  const [form, setForm] = useState(null)
  const { confirm } = useMessages()
  const query = useLoad(`usage/?${params({ ...range.range, page })}`)
  const reason = (r) => (r.product_name ? `Made ${r.product_name}` : r.reason_label)
  return (
    <Page title="Inventory" tabs={TABS} action={<Button icon={Plus} className="w-full sm:w-auto" onClick={() => setForm({})}>Record usage</Button>}>
      <div className="mb-4"><RangePicker state={range} all /></div>
      <Loaded query={query}>{(data) => (data.results.length === 0 ? <Empty title="No usage in these dates">Ingredients are taken out of stock by themselves when you record production with a recipe.</Empty> : (
        <>
          <Records rows={data.results}
            columns={[
              { label: 'Date', cell: (r) => <span className="num">{date(r.date)}</span> }, { label: 'Ingredient', cell: (r) => <span className="font-semibold">{r.ingredient_name}</span> },
              { label: 'Reason', cell: (r) => <>{reason(r)}{r.note && <span className="block text-sm text-muted">{r.note}</span>}</> },
              { label: 'Quantity', right: true, cell: (r) => qty(r.quantity, r.unit) }, { label: 'Cost', right: true, cell: (r) => money(r.cost) },
            ]}
            phone={{ title: (r) => r.ingredient_name, sub: (r) => `${date(r.date)}, ${reason(r)}`, side: (r) => qty(r.quantity, r.unit), note: (r) => money(r.cost) }}
            actions={(r) => !r.product_name && <><IconButton label="Edit usage" icon={Pencil} size={18} onClick={() => setForm(r)} /><IconButton label="Delete usage" icon={Trash2} size={18} onClick={() => confirm({ title: 'Delete this usage?', text: `${qty(r.quantity, r.unit)} of ${r.ingredient_name} goes back to stock.`, path: `usage/${r.id}/`, done: 'Usage deleted' })} /></>} />
          <Pager page={page} setPage={setPage} count={data.count} />
        </>
      ))}</Loaded>
      {form && <UsageForm usage={form.id ? form : null} onClose={() => setForm(null)} />}
    </Page>
  )
}
function UsageForm({ usage, onClose }) {
  const ingredients = useLoad('ingredients/')
  const save = useSave()
  const key = useRef(newKey())
  const { toast } = useMessages()
  const { values, set, bind } = useForm(usage || { ingredient: '', date: today(), quantity: '', reason: 'spoiled', note: '' })
  const chosen = (ingredients.data || []).find((i) => i.id === Number(values.ingredient))
  const fields = save.error?.fields || {}
  const { ingredient, quantity, reason, note, date: day } = values
  return (
    <FormSheet title={usage ? 'Edit usage' : 'Record ingredient usage'} onClose={onClose} save={save} action="Save usage"
      onSubmit={() => save.run(usage ? `usage/${usage.id}/` : 'usage/', { method: usage ? 'PATCH' : 'POST', body: { ingredient, quantity, reason, note, date: day, ...(usage ? {} : { client_key: key.current }) } }, () => { toast('Usage saved'); onClose() })}>
      <Select label="Ingredient" value={ingredient} onChange={(e) => set('ingredient', Number(e.target.value))} error={fields.ingredient && 'Choose an ingredient.'} hint={chosen && `${qty(chosen.current_stock, chosen.unit)} in stock`}>
        <option value="" disabled>Choose</option>{(ingredients.data || []).filter((i) => i.is_active).map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
      </Select>
      <Num label="Quantity" min={undefined} suffix={chosen?.unit} {...bind('quantity')} error={fields.quantity} hint={chosen && smallUnit(quantity, chosen.unit)} />
      <Select label="Reason" {...bind('reason')} hint={REASONS[reason][1]}>{Object.entries(REASONS).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}</Select>
      <Text label="Date" type="date" max={today()} {...bind('date')} error={fields.date} />
      <Text label="Note (optional)" maxLength={255} {...bind('note')} />
    </FormSheet>
  )
}
