import { Database, FileSpreadsheet, LogOut, Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { CategoryForm, KINDS } from '../components/ExpenseForm'
import { Badge, Button, Card, Empty, IconButton, Loaded, Notice, Page, Pager, Text, Toggle, useMessages } from '../components/ui'
import { dateTime, money } from '../lib/format'
import { params, useDebounced, useForm, useLoad, useSave } from '../lib/hooks'

const TABS = [['/settings/business', 'Business'], ['/settings/prices', 'Prices'], ['/settings/categories', 'Categories'], ['/settings/data', 'Backup and data'], ['/settings/account', 'Account'], ['/settings/history', 'Transaction history']]

export default function Settings({ user, onUser, signOut }) {
  const { section } = useParams()
  const body = {
    business: <Business user={user} onUser={onUser} />, prices: <Prices />, categories: <Categories />, data: <Data />,
    account: <Account user={user} onUser={onUser} signOut={signOut} />, history: <Log />,
  }[section]
  return <Page title="Settings" tabs={TABS}>{body || <Empty title="This page doesn't exist" />}</Page>
}

function Business({ user, onUser }) {
  const query = useLoad('profile/')
  return <Loaded query={query}>{(profile) => <Profile profile={profile} done={(p) => onUser({ ...user, business: p.name, instagram: p.instagram, block_oversell: p.block_oversell })} />}</Loaded>
}
function Profile({ profile, done }) {
  const save = useSave()
  const { toast } = useMessages()
  const { values, set, bind } = useForm(profile)
  const fields = save.error?.fields || {}
  return (
    <form noValidate className="max-w-xl space-y-4" onSubmit={(e) => { e.preventDefault(); save.run('profile/', { method: 'PUT', body: values }, (p) => { toast('Business details saved'); done(p) }) }}>
      <Text label="Business name" maxLength={120} {...bind('name')} error={fields.name} />
      <Text label="Instagram" maxLength={80} {...bind('instagram')} error={fields.instagram} />
      <Text label="Phone" type="tel" maxLength={20} {...bind('phone')} error={fields.phone} />
      <Text label="Stall address" maxLength={255} {...bind('address')} error={fields.address} />
      <Toggle label="Stop sales when stock runs out" hint="When this is off, you can sell first and record production later." checked={values.block_oversell} onChange={(v) => set('block_oversell', v)} />
      {save.error && <Notice tone="bad">{save.error.message}</Notice>}
      <Button type="submit" busy={save.busy}>Save details</Button>
    </form>
  )
}

function Prices() {
  const query = useLoad('products/')
  const save = useSave()
  const { toast } = useMessages()
  const [typed, setTyped] = useState({})
  return (
    <Loaded query={query}>{(products) => {
      const changed = products.filter((p) => typed[p.id] !== undefined && typed[p.id] !== '' && Number(typed[p.id]) !== Number(p.selling_price))
      return (
        <form noValidate className="max-w-xl" onSubmit={(e) => { e.preventDefault(); save.run('products/prices/', { body: { prices: changed.map((p) => ({ id: p.id, selling_price: typed[p.id] })) } }, () => { setTyped({}); toast('Prices saved') }) }}>
          <p className="mb-3 text-muted">New prices apply to new bills only. Old bills keep the price they were sold at.</p>
          <ul className="divide-y divide-line rounded-2xl bg-beige px-4">{products.map((p) => (
            <li key={p.id} className="flex items-center justify-between gap-3 py-2.5">
              <label htmlFor={`price-${p.id}`} className="min-w-0"><span className="font-semibold">{p.name}</span><span className="num block text-sm text-muted">{p.selling_price > 0 ? `Now ${money(p.selling_price)} per ${p.unit}` : `No price yet, per ${p.unit}`}</span></label>
              <span className="relative w-32 shrink-0"><span aria-hidden className="absolute top-1/2 left-3.5 -translate-y-1/2 text-muted">₹</span><input id={`price-${p.id}`} type="number" inputMode="decimal" min="0" step="any" className="field num pl-8" onWheel={(e) => e.currentTarget.blur()}
                value={typed[p.id] ?? (p.selling_price > 0 ? p.selling_price : '')} onChange={(e) => setTyped({ ...typed, [p.id]: e.target.value })} /></span>
            </li>
          ))}</ul>
          {save.error && <div className="mt-4"><Notice tone="bad">{save.error.message}</Notice></div>}
          <Button type="submit" className="mt-4 w-full sm:w-auto" busy={save.busy} disabled={!changed.length}>{changed.length ? `Save ${changed.length} ${changed.length === 1 ? 'price' : 'prices'}` : 'Save prices'}</Button>
        </form>
      )
    }}</Loaded>
  )
}

function Categories() {
  const query = useLoad('expense-categories/')
  const save = useSave()
  const { confirm } = useMessages()
  const [form, setForm] = useState(null)
  return (
    <>
      <Button icon={Plus} className="mb-4" onClick={() => setForm({})}>New category</Button>
      {save.error && <div className="mb-4"><Notice tone="bad">{save.error.message}</Notice></div>}
      <Loaded query={query}>{(rows) => (
        <div className="grid items-start gap-5 md:grid-cols-2">{Object.entries(KINDS).map(([kind, title]) => (
          <Card key={kind} title={title}>
            <ul className="divide-y divide-line">{rows.filter((c) => c.kind === kind).map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-x-2 py-0.5"><span className={c.is_active ? '' : 'text-muted'}>{c.name} {!c.is_active && <Badge>Off</Badge>}</span>
                <span className="ml-auto flex items-center"><Button small look="plain" className="px-3 hover:bg-cream" onClick={() => save.run(`expense-categories/${c.id}/`, { method: 'PATCH', body: { is_active: !c.is_active } })}>{c.is_active ? 'Turn off' : 'Turn on'}</Button>
                  <IconButton label={`Rename ${c.name}`} icon={Pencil} size={17} className="hover:bg-cream" onClick={() => setForm(c)} />
                  <IconButton label={`Delete ${c.name}`} icon={Trash2} size={17} className="hover:bg-cream" onClick={() => confirm({ title: `Delete ${c.name}?`, text: 'This only works if it has never been used. Otherwise turn it off.', path: `expense-categories/${c.id}/`, done: `${c.name} deleted` })} /></span></li>
            ))}</ul>
          </Card>
        ))}</div>
      )}</Loaded>
      {form && <CategoryForm category={form.id ? form : null} onClose={() => setForm(null)} />}
    </>
  )
}

function Data() {
  const link = 'mt-4 inline-flex min-h-12 items-center gap-2 rounded-full bg-cocoa px-6 font-semibold text-cream hover:bg-cocoa-soft'
  return (
    <div className="grid items-start gap-5 md:grid-cols-2">
      <Card title="Backup"><p>Downloads every record and photo in one zip file. Do this every week and keep a copy outside this computer, such as in Google Drive. The file holds all your business data, so keep it private.</p>
        <a className={link} href="/api/backup/" download><Database size={18} aria-hidden />Download backup</a>
        <p className="mt-4 text-muted">To bring a backup back, follow "Restore a backup" in the README file.</p></Card>
      <Card title="Excel export"><p>Downloads products, bills, expenses, stock, production, wastage and closings in one Excel file, with a sheet for each.</p>
        <a className={link} href="/api/export/" download><FileSpreadsheet size={18} aria-hidden />Download Excel file</a></Card>
    </div>
  )
}

function Account({ user, onUser, signOut }) {
  const save = useSave()
  const network = useLoad('network/')
  const { toast } = useMessages()
  const { values, setValues, bind } = useForm({ current: '', new: '', again: '' })
  const [mismatch, setMismatch] = useState(false)
  const fields = save.error?.fields || {}
  const submit = (e) => {
    e.preventDefault()
    setMismatch(values.new !== values.again)
    if (values.new !== values.again) return
    save.run('password/', { body: { current: values.current, new: values.new } }, (session) => { onUser(session); setValues({ current: '', new: '', again: '' }); toast('Password changed') })
  }
  return (
    <div className="grid items-start gap-5 md:grid-cols-2">
      <Card title="Change password">
        <form noValidate className="space-y-4" onSubmit={submit}>
          <input type="text" autoComplete="username" value={user.username} readOnly hidden />
          <Text label="Current password" type="password" autoComplete="current-password" {...bind('current')} error={fields.current} />
          <Text label="New password" type="password" autoComplete="new-password" {...bind('new')} error={fields.new} hint="At least 8 characters, not only numbers." />
          <Text label="New password again" type="password" autoComplete="new-password" {...bind('again')} error={mismatch ? 'The two passwords are different.' : null} />
          {save.error && !fields.current && !fields.new && <Notice tone="bad">{save.error.message}</Notice>}
          <Button type="submit" busy={save.busy}>Change password</Button>
        </form>
      </Card>
      <div className="space-y-5">
        <Card title="Use it on your phone">
          <p>{network.data?.online ? 'Open this address on your phone:' : 'Connect the phone to the same Wi-Fi as this computer, then open:'}</p>
          <ul className="my-2 text-lg font-bold">{(network.data?.addresses || []).map((a) => <li key={a} className="break-all select-all">{a}</li>)}</ul>
          <p className="text-muted">In the phone's browser menu, choose "Add to Home screen" to open it like an app.</p>
        </Card>
        <Card title="Signed in"><p>You are signed in as <strong>{user.username}</strong>.</p><Button look="dark" className="mt-3" icon={LogOut} onClick={signOut}>Log out</Button></Card>
      </div>
    </div>
  )
}

const ENTITIES = ['Sale', 'Expense', 'Product', 'Recipe', 'Ingredient', 'Ingredient usage', 'Production', 'Wastage', 'Cash adjustment', 'Daily closing', 'Expense category', 'Business profile', 'Account', 'Backup']
const HIDE = new Set(['id', 'items', 'used', 'lines', 'ingredient', 'category', 'product', 'kind', 'has_recipe', 'is_low'])
const text = (v) => (v === null || v === '' || v === undefined ? 'empty' : v === true ? 'yes' : v === false ? 'no' : String(v))
function Log() {
  const [page, setPage] = useState(1)
  const [entity, setEntity] = useState('')
  const [typed, setTyped] = useState('')
  const search = useDebounced(typed)
  useEffect(() => setPage(1), [entity, search])
  const query = useLoad(`history/?${params({ page, entity, search })}`)
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <select aria-label="Record type" className="field sm:w-52" value={entity} onChange={(e) => setEntity(e.target.value)}><option value="">All records</option>{ENTITIES.map((e) => <option key={e}>{e}</option>)}</select>
        <label className="relative w-full sm:w-64"><span className="sr-only">Search history</span><Search size={18} aria-hidden className="absolute top-3.5 left-3.5 text-muted" /><input type="search" placeholder="Search" className="field pl-10" value={typed} onChange={(e) => setTyped(e.target.value)} /></label>
      </div>
      <Loaded query={query}>{(data) => (data.results.length === 0 ? <Empty title="Nothing here yet">Every entry, edit, cancellation and deletion is listed here.</Empty> : (
        <>
          <ul className="divide-y divide-line rounded-2xl border border-line bg-paper px-4">{data.results.map((h) => (
            <li key={h.id} className="py-3">
              <p><span className="font-semibold">{h.entity} {h.action}</span>{h.label && `: ${h.label}`}</p>
              <p className="num text-[0.9375rem] text-muted">{dateTime(h.created_at)}{h.user && `, ${h.user}`}</p>
              {h.changes.before && h.changes.after && <ul className="num mt-1 text-[0.9375rem]">{Object.keys(h.changes.after).filter((k) => !HIDE.has(k) && typeof h.changes.after[k] !== 'object').map((k) => <li key={k}>{k.replaceAll('_', ' ')}: {text(h.changes.before[k])} to {text(h.changes.after[k])}</li>)}</ul>}
              {h.action === 'cancelled' && h.changes.after?.reason && <p>Reason: {h.changes.after.reason}</p>}
            </li>
          ))}</ul>
          <Pager page={page} setPage={setPage} count={data.count} />
        </>
      ))}</Loaded>
    </>
  )
}
