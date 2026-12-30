import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Button, Card, Empty, Loaded, Notice, Page, Paid, RangePicker, Records, useMessages, useRange } from '../components/ui'
import { compactMoney, date, dayMonth, longDate, money, monthName, number, percent, PRESETS, time, today } from '../lib/format'
import { params, useLoad, useSave } from '../lib/hooks'

const SERIES = {
  sales: ['Sales', 'var(--color-chart-sales)'], expenses: ['Expenses', 'var(--color-chart-expense)'],
  profit: ['Profit', 'var(--color-chart-profit)'], cash_sales: ['Cash', 'var(--color-chart-cash)'], upi_sales: ['UPI', 'var(--color-chart-upi)'],
}

export default function Dashboard() {
  const state = useRange('today')
  const query = useLoad(`dashboard/?${params(state.range)}`)
  return (
    <Page title="Dashboard" action={<RangePicker state={state} />}>
      <Loaded query={query}>{(data) => <Overview data={data} preset={state.preset} />}</Loaded>
    </Page>
  )
}

function Overview({ data, preset }) {
  const t = data.totals
  const when = { today: "Today's ", yesterday: "Yesterday's " }[preset]
  const name = (text) => (when ? when + text : text[0].toUpperCase() + text.slice(1))
  return (
    <div className="space-y-5">
      <Setup setup={data.setup} />
      <LowStock items={data.low_stock} />

      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label={name('total sales')} value={t.revenue} />
        <Stat label={name('total expenses')} value={t.business_expenses} note={t.stock_purchases > 0 ? `${money(t.stock_purchases)} of it is stock` : null} />
        <Stat label={name('net profit')} value={t.net_profit} strong note={t.profit_margin === null ? null : `${percent(t.profit_margin)} of sales`} />
        <Stat label="Cash collection" value={t.cash_sales} />
        <Stat label="UPI collection" value={t.upi_sales} />
        <Stat label="Total orders" text={number(t.orders)} />
        <Stat label="Monthly sales" value={data.month.sales} note="This month so far" />
        <Stat label="Monthly profit" value={data.month.profit} note="This month so far" />
      </dl>

      <HowProfit t={t} label={preset === 'custom' ? 'these dates' : PRESETS[preset].toLowerCase()} stock={data.stock_value} />

      <div className="grid gap-5 lg:grid-cols-2">
        <Chart title="Daily sales and expenses" rows={data.daily} keys={['sales', 'expenses']} x="date" format={dayMonth} full={longDate} />
        <Chart title="Monthly revenue and profit" rows={data.monthly} keys={['sales', 'profit']} rename={{ sales: 'Revenue' }} x="month" format={monthName} full={monthName} />
        <ProductChart rows={data.products.filter((p) => p.sales > 0)} />
        <Chart title="Cash and UPI collection" rows={data.daily} keys={['cash_sales', 'upi_sales']} x="date" format={dayMonth} full={longDate} stacked />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <section>
          <Heading title="Recent sales" to="/sales/history" />
          {data.recent_sales.length === 0 ? <Empty title="No sales in these dates" action={<Link className="font-semibold text-carrot-deep underline" to="/sales">Make a bill</Link>} /> : (
            <Records rows={data.recent_sales} dim={(r) => r.status === 'cancelled'}
              columns={[
                { label: 'Bill', cell: (r) => <><span className="font-semibold">{r.bill_number}</span><div className="text-sm text-muted">{r.items.map((i) => `${number(i.quantity)} ${i.product_name}`).join(', ')}</div></> },
                { label: 'Paid by', cell: (r) => <Paid by={r.payment_method} /> },
                { label: 'Total', right: true, cell: (r) => (r.status === 'cancelled' ? 'Cancelled' : money(r.total)) },
              ]}
              phone={{
                title: (r) => r.items.map((i) => `${number(i.quantity)} ${i.product_name}`).join(', '),
                sub: (r) => `${r.bill_number}, ${r.business_date === today() ? time(r.sold_at) : date(r.business_date)}`,
                side: (r) => (r.status === 'cancelled' ? 'Cancelled' : money(r.total)), note: (r) => <Paid by={r.payment_method} />,
              }} />
          )}
        </section>
        <section>
          <Heading title="Recent expenses" to="/expenses" />
          {data.recent_expenses.length === 0 ? <Empty title="No expenses in these dates" action={<Link className="font-semibold text-carrot-deep underline" to="/expenses">Add an expense</Link>} /> : (
            <Records rows={data.recent_expenses}
              columns={[
                { label: 'Category', cell: (r) => <><span className="font-semibold">{r.category_name}</span>{r.description && <div className="text-sm text-muted">{r.description}</div>}</> },
                { label: 'Paid by', cell: (r) => <Paid by={r.payment_method} /> },
                { label: 'Amount', right: true, cell: (r) => money(r.amount) },
              ]}
              phone={{ title: (r) => r.category_name, sub: (r) => `${date(r.date)}${r.description ? `, ${r.description}` : ''}`, side: (r) => money(r.amount), note: (r) => <Paid by={r.payment_method} /> }} />
          )}
        </section>
      </div>
    </div>
  )
}

const Heading = ({ title, to }) => (
  <div className="mb-2 flex items-baseline justify-between"><h2 className="text-lg font-bold">{title}</h2><Link to={to} className="py-1 font-semibold text-carrot-deep underline underline-offset-4">See all</Link></div>
)

function Stat({ label, value, text, note, strong }) {
  return (
    <div className={`rounded-2xl p-4 ${strong ? 'bg-cocoa text-cream' : 'bg-beige'}`}>
      <dt className={strong ? 'text-[#ecd5b8]' : 'text-muted'}>{label}</dt>
      <dd className="num mt-0.5 text-2xl leading-tight font-bold break-words sm:text-[1.75rem]">{text ?? money(value)}</dd>
      {note && <dd className={`num mt-1 text-sm ${strong ? 'text-[#ecd5b8]' : 'text-muted'}`}>{note}</dd>}
    </div>
  )
}

/** The profit sum written out like a bill, so it is clear why profit is not sales minus expenses. */
function HowProfit({ t, label, stock }) {
  const save = useSave()
  const { toast } = useMessages()
  const lines = [['Sales', t.revenue], ['Cost of items sold', -t.cogs], ['Running costs', -t.operating_expenses], ['Wastage', -t.wastage_cost]]
  return (
    <Card title={`How profit was worked out, ${label}`}>
      <div className="grid gap-5 md:grid-cols-[3fr_2fr]">
        <dl className="receipt rounded-t-lg px-4 pt-3">
          {lines.map(([name, value], i) => (
            <div key={name} className="flex justify-between gap-4 py-1.5"><dt>{i ? `Less ${name.toLowerCase()}` : name}</dt><dd className="num font-semibold">{money(value)}</dd></div>
          ))}
          <div className="mt-1 flex justify-between gap-4 border-t-2 border-cocoa pt-2 text-xl font-bold"><dt>Net profit</dt><dd className={`num ${t.net_profit < 0 ? 'text-bad' : 'text-good'}`}>{money(t.net_profit)}</dd></div>
        </dl>
        <div className="space-y-2 self-center">
          <p>Stock you buy is not taken from profit until it is cooked and sold, or wasted.</p>
          <p>You have <strong className="num">{money(stock.total)}</strong> in stock now: {money(stock.ingredients)} of ingredients and {money(stock.products)} of ready products.</p>
          {t.personal_expenses > 0 && <p>Personal spending of {money(t.personal_expenses)} is left out of profit.</p>}
        </div>
      </div>
      {t.items_without_cost > 0 && (
        <div className="mt-4">
          <Notice action={<Button small look="dark" busy={save.busy} onClick={() => save.run('sales/fill-missing-costs/', {}, (r) => toast(r.updated ? `Cost added to ${r.updated} sold items` : 'Set a production cost in Products first'))}>Add missing costs</Button>}>
            {t.items_without_cost === 1 ? '1 sold item has' : `${t.items_without_cost} sold items have`} no cost saved, so profit looks higher than it really is. Set the production cost in <Link to="/products" className="font-semibold underline">Products</Link>, then add it here.
          </Notice>
        </div>
      )}
      {t.items_with_estimated_cost > 0 && <div className="mt-4"><Notice>{t.items_with_estimated_cost === 1 ? '1 item was' : `${t.items_with_estimated_cost} items were`} sold before production was recorded, so the cost is an estimate. <Link to="/production" className="font-semibold underline">Record the production</Link> to correct it.</Notice></div>}
      {save.error && <div className="mt-4"><Notice tone="bad">{save.error.message}</Notice></div>}
    </Card>
  )
}

function Setup({ setup }) {
  if (!setup.prices_missing && (setup.has_sales || !setup.costs_missing)) return null
  return (
    <Notice action={<Link to={setup.prices_missing ? '/settings/prices' : '/products/recipes'} className="rounded-full bg-cocoa px-4 py-2 font-semibold text-cream">{setup.prices_missing ? 'Set prices' : 'Add recipes'}</Link>}>
      {setup.prices_missing
        ? `${setup.prices_missing} ${setup.prices_missing === 1 ? 'product has' : 'products have'} no selling price yet. Set it before you start selling.`
        : `${setup.costs_missing} ${setup.costs_missing === 1 ? 'product has' : 'products have'} no cost yet. Add a recipe or type a production cost, so profit is right.`}
    </Notice>
  )
}
function LowStock({ items }) {
  if (!items.length) return null
  return (
    <Notice action={<Link to="/inventory" className="font-semibold underline underline-offset-4">Open inventory</Link>}>
      <strong>Low stock:</strong> {items.map((i) => `${i.name} (${number(i.stock)} ${i.unit})`).join(', ')}
    </Notice>
  )
}

/* ---------- Charts ---------- */

const axis = { tick: { fill: '#6f5443', fontSize: 13 }, tickLine: false, axisLine: { stroke: '#e3d0b5' } }

function Frame({ title, legend, table, empty, children }) {
  const [asTable, setAsTable] = useState(false)
  return (
    <Card title={title} side={!empty && <Button small look="plain" className="-my-2 -mr-2 px-2" onClick={() => setAsTable(!asTable)}>{asTable ? 'Show chart' : 'Show numbers'}</Button>}>
      {empty ? <p className="py-10 text-center text-muted">Nothing to show for these dates yet.</p> : asTable ? table : <>{legend}{children}</>}
    </Card>
  )
}
function Table({ head, rows }) {
  return (
    <div className="max-h-72 overflow-auto">
      <table className="w-full"><thead><tr>{head.map((h, i) => <th key={h} className={`py-1.5 ${i ? 'text-right' : 'text-left'}`}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r[0]} className="border-t border-line">{r.map((c, i) => <td key={i} className={`num py-1.5 ${i ? 'text-right' : ''}`}>{c}</td>)}</tr>)}</tbody></table>
    </div>
  )
}
function Tip({ active, payload, label, full, names }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-xl border border-line bg-paper px-3 py-2 shadow-lg">
      <p className="font-semibold">{full(label)}</p>
      {payload.map((p) => <p key={p.dataKey} className="num flex items-center gap-2"><i aria-hidden className="size-2.5 rounded-full" style={{ background: p.fill }} />{names[p.dataKey]} {money(p.value)}</p>)}
    </div>
  )
}

function Chart({ title, rows, keys, rename = {}, x, format, full, stacked }) {
  const names = Object.fromEntries(keys.map((k) => [k, rename[k] || SERIES[k][0]]))
  const empty = rows.every((r) => keys.every((k) => !r[k]))
  const narrow = rows.length > 14
  return (
    <Frame title={title} empty={empty}
      legend={<ul className="mb-2 flex gap-4">{keys.map((k) => <li key={k} className="flex items-center gap-1.5"><i aria-hidden className="size-3 rounded-sm" style={{ background: SERIES[k][1] }} />{names[k]}</li>)}</ul>}
      table={<Table head={['Date', ...keys.map((k) => names[k])]} rows={rows.map((r) => [x === 'month' ? format(r[x]) : date(r[x]), ...keys.map((k) => money(r[k]))])} />}>
      <div className="h-60">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 6, right: 4, bottom: 0, left: 0 }} barGap={2} barCategoryGap={narrow ? '18%' : '28%'}>
            <CartesianGrid vertical={false} stroke="#e3d0b5" />
            <XAxis dataKey={x} tickFormatter={format} {...axis} minTickGap={14} />
            <YAxis tickFormatter={compactMoney} width={58} {...axis} axisLine={false} />
            <Tooltip cursor={{ fill: '#3b211612' }} content={<Tip full={full} names={names} />} />
            {keys.map((k, i) => (
              <Bar key={k} dataKey={k} name={names[k]} fill={SERIES[k][1]} maxBarSize={24} stackId={stacked ? 'one' : undefined} isAnimationActive={false}
                stroke={stacked ? 'var(--color-beige)' : undefined} strokeWidth={stacked ? 1 : 0} radius={stacked && i === 0 ? 0 : [4, 4, 0, 0]} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Frame>
  )
}

function ProductChart({ rows }) {
  return (
    <Frame title="Product-wise sales" empty={rows.length === 0}
      table={<Table head={['Product', 'Sold', 'Sales']} rows={rows.map((r) => [r.name, `${number(r.quantity)} ${r.unit}`, money(r.sales)])} />}>
      <div style={{ height: Math.max(130, rows.length * 46 + 10) }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 76, bottom: 0, left: 0 }}>
            <XAxis type="number" hide />
            <YAxis type="category" dataKey="name" width={128} {...axis} axisLine={false} tick={{ fill: '#3b2116', fontSize: 14 }} />
            <Tooltip cursor={{ fill: '#3b211612' }} content={<Tip full={(l) => l} names={{ sales: 'Sales' }} />} />
            <Bar dataKey="sales" fill="var(--color-chart-sales)" maxBarSize={22} radius={[0, 4, 4, 0]} isAnimationActive={false}>
              <LabelList dataKey="sales" position="right" formatter={money} style={{ fill: '#3b2116', fontWeight: 600, fontSize: 14 }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Frame>
  )
}
