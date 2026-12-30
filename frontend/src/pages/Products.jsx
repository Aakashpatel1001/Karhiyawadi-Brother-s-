import { Pencil, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Badge, Button, Card, Empty, FormSheet, IconButton, Loaded, Notice, Num, Page, Photo, Records, Select, Text, Toggle, useMessages } from '../components/ui'
import { withPhoto } from '../lib/api'
import { money, number, percent, qty, smallUnit, UNITS } from '../lib/format'
import { useForm, useLoad, useSave } from '../lib/hooks'

const TABS = [['/products', 'Products'], ['/products/recipes', 'Recipes and cost']]

export function ProductList() {
  const query = useLoad('products/')
  const [form, setForm] = useState(null)
  const { confirm } = useMessages()
  const profit = (p) => (p.selling_price > 0 && p.production_cost > 0 ? money(p.selling_price - p.production_cost) : '–')
  return (
    <Page title="Products" tabs={TABS} action={<Button icon={Plus} className="w-full sm:w-auto" onClick={() => setForm({})}>Add product</Button>}>
      <Loaded query={query}>{(rows) => (rows.length === 0 ? <Empty title="No products yet">Add what you sell at the stall.</Empty> : (
        <Records rows={rows} dim={(p) => !p.is_active}
          columns={[
            { label: 'Product', cell: (p) => <span className="flex items-center gap-3">{p.image && <img src={p.image} alt="" className="size-10 rounded-lg object-cover" />}<span><span className="font-semibold">{p.name}</span> {!p.is_active && <Badge>Inactive</Badge>}<span className="block text-sm text-muted">{p.category_name}</span></span></span> },
            { label: 'Selling price', right: true, cell: (p) => (p.selling_price > 0 ? <strong>{money(p.selling_price)}</strong> : <Badge tone="warn">Not set</Badge>) },
            { label: 'Production cost', right: true, cell: (p) => (p.production_cost > 0 ? money(p.production_cost) : <Badge tone="warn">Not set</Badge>) },
            { label: 'Profit each', right: true, cell: profit }, { label: 'Available', right: true, cell: (p) => qty(p.available_quantity, p.unit) },
          ]}
          phone={{
            title: (p) => <>{p.name} {!p.is_active && <Badge>Inactive</Badge>}</>, sub: (p) => <span className="num">Cost {p.production_cost > 0 ? money(p.production_cost) : 'not set'}, {qty(p.available_quantity, p.unit)} available</span>,
            side: (p) => (p.selling_price > 0 ? money(p.selling_price) : <Badge tone="warn">No price</Badge>),
          }}
          actions={(p) => <><IconButton label={`Edit ${p.name}`} icon={Pencil} size={18} onClick={() => setForm(p)} /><IconButton label={`Delete ${p.name}`} icon={Trash2} size={18}
            onClick={() => confirm({ title: `Delete ${p.name}?`, text: 'It will no longer show in your products or on the sales page. Old bills and reports keep it.', path: `products/${p.id}/`, done: `${p.name} deleted` })} /></>} />
      ))}</Loaded>
      {form && <ProductForm product={form.id ? form : null} onClose={() => setForm(null)} />}
    </Page>
  )
}

function ProductForm({ product, onClose }) {
  const categories = useLoad('product-categories/')
  const save = useSave()
  const addCategory = useSave()
  const { toast } = useMessages()
  const [newCategory, setNewCategory] = useState(null)
  const { values, set, bind } = useForm(product ? { ...product, set_quantity: product.available_quantity } : { name: '', category: '', selling_price: '', production_cost: '', unit: 'cup', set_quantity: '', is_active: true, image: undefined })
  const fields = save.error?.fields || {}
  const submit = () => {
    const body = withPhoto({
      name: values.name.trim(), category: values.category, unit: values.unit, is_active: values.is_active, image: values.image,
      selling_price: values.selling_price || 0, production_cost: values.production_cost || 0,
      ...(product && Number(values.set_quantity) === Number(product.available_quantity) ? {} : { set_quantity: values.set_quantity === '' ? null : values.set_quantity }),
    }, 'image')
    save.run(product ? `products/${product.id}/` : 'products/', { method: product ? 'PATCH' : 'POST', body }, (p) => { toast(`${p.name} saved`); onClose() })
  }
  return (
    <FormSheet title={product ? `Edit ${product.name}` : 'Add product'} onClose={onClose} onSubmit={submit} save={save} action={product ? 'Save changes' : 'Add product'}>
      <Text label="Product name" maxLength={120} {...bind('name')} error={fields.name} />
      {newCategory === null ? (
        <div className="flex items-start gap-2">
          <Select label="Category" className="min-w-0 flex-1" value={values.category} onChange={(e) => set('category', Number(e.target.value))} error={fields.category && 'Choose a category.'}>
            <option value="" disabled>Choose</option>{(categories.data || []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
          <Button look="soft" className="mt-7 px-4" onClick={() => setNewCategory('')}>New</Button>
        </div>
      ) : (
        <div className="flex items-end gap-2">
          <Text label="New category name" className="min-w-0 flex-1" value={newCategory} maxLength={80} onChange={(e) => setNewCategory(e.target.value)} />
          <Button look="dark" className="px-4" busy={addCategory.busy} onClick={() => addCategory.run('product-categories/', { body: { name: newCategory } }, (c) => { set('category', c.id); setNewCategory(null) })}>Add</Button>
        </div>
      )}
      {addCategory.error && <Notice tone="bad">{addCategory.error.message}</Notice>}
      <div className="grid grid-cols-2 gap-3">
        <Num label="Selling price" prefix="₹" {...bind('selling_price')} error={fields.selling_price} />
        <Num label="Production cost" prefix="₹" {...bind('production_cost')} error={fields.production_cost} />
        <Select label="Unit" {...bind('unit')}>{[...new Set([values.unit, ...UNITS])].map((u) => <option key={u}>{u}</option>)}</Select>
        <Num label="Available now" suffix={values.unit} {...bind('set_quantity')} error={fields.set_quantity} />
      </div>
      <p className="text-[0.9375rem] text-muted">Production and sales change the available quantity by themselves. Type here only for opening stock or to correct a count. Old bills keep the price they were sold at.</p>
      <Photo label="Photo (optional)" value={values.image} onChange={(v) => set('image', v)} error={fields.image} />
      <Toggle label="Active" hint="Turn off to hide it from the sales page." checked={values.is_active} onChange={(v) => set('is_active', v)} />
    </FormSheet>
  )
}

/* ---------- Recipes ---------- */

export function Recipes() {
  const query = useLoad('products/recipes/')
  const save = useSave()
  const [form, setForm] = useState(null)
  const [result, setResult] = useState(null)
  const { confirm } = useMessages()
  const recalculate = () => save.run('products/recalculate-costs/', {}, (r) => setResult(r.changed))
  return (
    <Page title="Products" tabs={TABS}>
      <Loaded query={query}>{(rows) => (
        <div className="space-y-4">
          {rows.some((r) => r.recipe) && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="max-w-xl text-muted">Costs below use your latest purchase prices. After prices change, update the production cost for future sales. Old sales stay the same.</p>
              <Button look="dark" icon={RefreshCw} busy={save.busy} onClick={recalculate}>Update production costs</Button>
            </div>
          )}
          {save.error && <Notice tone="bad">{save.error.message}</Notice>}
          {result && <Notice tone="good">{result.length ? result.map((c) => `${c.name}: ${money(c.before)} to ${money(c.after)}`).join('. ') : 'Production costs were already up to date.'}</Notice>}
          <div className="grid gap-4 md:grid-cols-2">
            {rows.map((p) => (
              <Card key={p.product} title={p.product_name} side={p.recipe && <span className="-my-2 flex"><IconButton label={`Edit recipe for ${p.product_name}`} icon={Pencil} size={18} className="hover:bg-cream" onClick={() => setForm(p)} /><IconButton label={`Delete recipe for ${p.product_name}`} icon={Trash2} size={18} className="hover:bg-cream"
                onClick={() => confirm({ title: 'Delete this recipe?', text: `${p.product_name} will use the production cost you type instead.`, path: `products/${p.product}/recipe/`, done: 'Recipe deleted' })} /></span>}>
                {p.recipe ? <RecipeCost p={p} /> : <div><p className="mb-3 text-muted">No recipe yet.</p><Button small look="dark" icon={Plus} onClick={() => setForm(p)}>Add recipe</Button></div>}
              </Card>
            ))}
          </div>
        </div>
      )}</Loaded>
      {form && <RecipeForm product={form} onClose={() => setForm(null)} />}
    </Page>
  )
}

function RecipeCost({ p }) {
  const r = p.recipe
  const facts = [['Batch cost', money(r.batch_cost)], [`Cost per ${p.unit}`, money(r.unit_cost)], ['Selling price', p.selling_price > 0 ? money(p.selling_price) : 'Not set'], [`Profit per ${p.unit}`, p.selling_price > 0 ? money(r.profit_per_unit) : '–'], ['Profit margin', percent(r.margin)]]
  const free = r.lines.filter((l) => !(l.price > 0)).map((l) => l.ingredient_name)
  return (
    <>
      <p>One batch makes <strong>{qty(r.batch_yield, p.unit)}</strong></p>
      <ul className="my-2 divide-y divide-line border-y border-line">{r.lines.map((l) => <li key={l.ingredient} className="flex justify-between gap-3 py-1.5"><span>{l.ingredient_name} <span className="num text-muted">{smallUnit(l.quantity, l.unit) || qty(l.quantity, l.unit)}</span></span><span className="num">{money(l.cost)}</span></li>)}</ul>
      <dl>{facts.map(([k, v], i) => <div key={k} className={`flex justify-between py-0.5 ${i > 2 ? 'font-bold' : ''}`}><dt>{k}</dt><dd className="num">{v}</dd></div>)}</dl>
      {free.length > 0 && <div className="mt-3"><Notice>No purchase price yet for {free.join(', ')}, so this cost is too low. Record a purchase first.</Notice></div>}
    </>
  )
}

function RecipeForm({ product, onClose }) {
  const ingredients = useLoad('ingredients/')
  const save = useSave()
  const { toast } = useMessages()
  const { values, set, bind } = useForm({
    batch_yield: product.recipe?.batch_yield ?? '', note: product.recipe?.note ?? '',
    items: product.recipe ? product.recipe.lines.map((l) => ({ ingredient: l.ingredient, quantity: l.quantity })) : [{ ingredient: '', quantity: '' }],
  })
  const list = ingredients.data || []
  const rows = values.items.filter((r) => r.ingredient && r.quantity)
  const cost = rows.reduce((sum, r) => { const i = list.find((x) => x.id === Number(r.ingredient)); return sum + (i ? (i.purchase_price || i.average_cost) * r.quantity : 0) }, 0)
  return (
    <FormSheet title={`Recipe for ${product.product_name}`} onClose={onClose} save={save} action="Save recipe"
      onSubmit={() => save.run(`products/${product.product}/recipe/`, { method: 'PUT', body: { ...values, items: rows } }, () => { toast('Recipe saved'); onClose() })}>
      <Num label="One batch makes" suffix={product.unit} {...bind('batch_yield')} error={save.error?.fields.batch_yield && 'Enter how much one batch makes.'} />
      <IngredientRows rows={values.items} onChange={(items) => set('items', items)} list={list} />
      {save.error?.fields.items && !rows.length && <p className="font-medium text-bad">Add at least one ingredient with its quantity.</p>}
      {cost > 0 && <p className="num rounded-xl bg-beige px-4 py-3">Batch cost <strong>{money(cost)}</strong>{values.batch_yield > 0 && <>, or <strong>{money(cost / values.batch_yield)}</strong> per {product.unit}</>}</p>}
    </FormSheet>
  )
}

export function IngredientRows({ rows, onChange, list }) {
  const change = (index, patch) => onChange(rows.map((r, i) => (i === index ? { ...r, ...patch } : r)))
  return (
    <fieldset>
      <legend className="mb-1 font-semibold">Ingredients used</legend>
      <ul className="space-y-2">
        {rows.map((row, i) => {
          const chosen = list.find((x) => x.id === Number(row.ingredient))
          const small = chosen && smallUnit(row.quantity, chosen.unit)
          return (
            <li key={i}>
              <div className="grid grid-cols-[minmax(0,1fr)_7.5rem_2.75rem] items-center gap-1.5">
                <select aria-label="Ingredient" className="field" value={row.ingredient} onChange={(e) => change(i, { ingredient: Number(e.target.value) })}>
                  <option value="" disabled>Choose</option>
                  {list.filter((x) => (x.is_active || x.id === Number(row.ingredient)) && (x.id === Number(row.ingredient) || !rows.some((r) => Number(r.ingredient) === x.id))).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                </select>
                <div className="relative"><input aria-label={`Quantity${chosen ? ` of ${chosen.name}` : ''}`} type="number" inputMode="decimal" step="any" min="0" className="field pr-13" value={row.quantity} onWheel={(e) => e.currentTarget.blur()} onChange={(e) => change(i, { quantity: e.target.value })} /><span className="absolute top-1/2 right-2.5 -translate-y-1/2 text-sm text-muted">{chosen?.unit}</span></div>
                <IconButton label="Remove this ingredient" icon={Trash2} size={18} onClick={() => onChange(rows.filter((_, x) => x !== i))} />
              </div>
              {small && <p className="num pr-14 text-right text-sm text-muted">{number(row.quantity)} {chosen.unit} is {small}</p>}
            </li>
          )
        })}
      </ul>
      <Button small look="plain" icon={Plus} className="mt-1" onClick={() => onChange([...rows, { ingredient: '', quantity: '' }])}>Add ingredient</Button>
    </fieldset>
  )
}
