import { useRef, useState } from 'react'
import { withPhoto } from '../lib/api'
import { money, newKey, smallUnit, today, UNITS } from '../lib/format'
import { useForm, useLoad, useSave } from '../lib/hooks'
import { Button, Choice, FormSheet, Num, Photo, PayChoice, Select, Text, useMessages } from './ui'

export const KINDS = { stock: 'Ingredients', operating: 'Other expenses', personal: 'Personal (not business)' }

/** One form for running costs and for buying ingredients, so nothing is entered twice. */
export function ExpenseForm({ expense, ingredient, stockOnly, onClose }) {
  const categories = useLoad('expense-categories/')
  const save = useSave()
  const { toast } = useMessages()
  const key = useRef(newKey())
  const [adding, setAdding] = useState(false)
  const { values, set, bind } = useForm(expense || {
    date: today(), category: '', description: '', amount: '', quantity: '', supplier: '', payment_method: '', bill_image: undefined,
  })
  const list = (categories.data || []).filter((c) => (c.is_active || c.id === values.category) && (!stockOnly || c.kind === 'stock'))
  const chosen = list.find((c) => (values.category ? c.id === Number(values.category) : ingredient && c.ingredient === ingredient))
  const fields = save.error?.fields || {}
  const isStock = chosen?.kind === 'stock'
  const each = isStock && values.quantity > 0 && values.amount > 0 ? values.amount / values.quantity : null

  const submit = () => {
    const body = withPhoto({
      date: values.date, category: chosen?.id ?? '', description: values.description, amount: values.amount, supplier: isStock ? values.supplier : '',
      quantity: values.quantity || null, payment_method: values.payment_method, bill_image: values.bill_image,
      ...(expense ? {} : { client_key: key.current }),
    }, 'bill_image')
    save.run(expense ? `expenses/${expense.id}/` : 'expenses/', { method: expense ? 'PATCH' : 'POST', body }, () => {
      toast(expense ? 'Changes saved' : isStock ? `${chosen.name} added to stock` : 'Expense saved')
      onClose()
    })
  }
  return (
    <>
      <FormSheet title={expense ? 'Edit expense' : stockOnly ? 'Record a purchase' : 'Add expense'} onClose={onClose} onSubmit={submit} save={save} action={expense ? 'Save changes' : stockOnly ? 'Save purchase' : 'Save expense'}>
        <div className="flex items-start gap-2">
          <Select label={stockOnly ? 'Ingredient' : 'Category'} className="min-w-0 flex-1" value={chosen?.id ?? ''} onChange={(e) => set('category', Number(e.target.value))} error={fields.category && 'Choose a category.'}>
            <option value="" disabled>Choose</option>
            {Object.entries(KINDS).map(([kind, label]) => {
              const inside = list.filter((c) => c.kind === kind)
              return inside.length > 0 && <optgroup key={kind} label={label}>{inside.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</optgroup>
            })}
          </Select>
          <Button look="soft" className="mt-7 px-4" onClick={() => setAdding(true)}>New</Button>
        </div>
        <Num label="Amount" prefix="₹" {...bind('amount')} error={fields.amount} />
        {chosen && chosen.kind !== 'personal' && (
          <Num label={isStock ? `Quantity bought (${chosen.ingredient_unit})` : 'Quantity (optional)'} {...bind('quantity')} error={fields.quantity}
            hint={isStock ? [smallUnit(values.quantity, chosen.ingredient_unit), each && `${money(each)} per ${chosen.ingredient_unit}`].filter(Boolean).join(', ') || 'This is added to your stock.' : null} />
        )}
        <PayChoice value={values.payment_method} onChange={(v) => set('payment_method', v)} error={fields.payment_method} />
        <Text label="Date" type="date" max={today()} {...bind('date')} error={fields.date} />
        <Text label="Description (optional)" maxLength={255} {...bind('description')} error={fields.description} />
        {isStock && <Text label="Bought from (optional)" maxLength={120} {...bind('supplier')} />}
        <Photo label="Bill photo (optional)" value={values.bill_image} onChange={(v) => set('bill_image', v)} error={fields.bill_image} />
      </FormSheet>
      {adding && <CategoryForm stockOnly={stockOnly} onClose={() => setAdding(false)} onDone={(c) => set('category', c.id)} />}
    </>
  )
}

export function CategoryForm({ category, stockOnly, onClose, onDone }) {
  const save = useSave()
  const { toast } = useMessages()
  const { values, set, bind } = useForm(category || { name: '', kind: stockOnly ? 'stock' : 'operating', unit: 'kg' })
  const fields = save.error?.fields || {}
  const submit = () => save.run(category ? `expense-categories/${category.id}/` : 'expense-categories/', { method: category ? 'PATCH' : 'POST', body: category ? { name: values.name } : values }, (c) => {
    toast(category ? 'Category renamed' : `${c.name} added`)
    onDone?.(c)
    onClose()
  })
  return (
    <FormSheet title={category ? 'Rename category' : stockOnly ? 'New ingredient' : 'New category'} onClose={onClose} onSubmit={submit} save={save} action={category ? 'Save name' : 'Add'}>
      <Text label="Name" maxLength={100} {...bind('name')} error={fields.name} />
      {!category && !stockOnly && <Choice label="Type" options={[['stock', 'Ingredient'], ['operating', 'Expense'], ['personal', 'Personal']]} value={values.kind} onChange={(v) => set('kind', v)} />}
      {!category && values.kind === 'stock' && <Select label="Measured in" {...bind('unit')} hint="An ingredient is also added to your inventory.">{UNITS.map((u) => <option key={u}>{u}</option>)}</Select>}
      {!category && values.kind === 'personal' && <p className="text-muted">Personal spending is taken out of your cash or UPI, but never out of business profit.</p>}
    </FormSheet>
  )
}
