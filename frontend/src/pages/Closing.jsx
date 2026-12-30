import { Pencil, Plus, Trash2 } from 'lucide-react'
import { useRef, useState } from 'react'
import { Badge, Button, Card, Choice, FormSheet, IconButton, Loaded, Notice, Num, Page, Pager, Records, Text, useMessages } from '../components/ui'
import { date, dateTime, longDate, money, newKey, today } from '../lib/format'
import { useForm, useLoad, useSave } from '../lib/hooks'
import { DayPicker } from './Production'

export default function Closing() {
  const [day, setDay] = useState(today())
  const query = useLoad(`closings/day/?date=${day}`)
  return (
    <Page title="Daily closing" action={<DayPicker day={day} setDay={setDay} />}>
      <Loaded query={query}>{(data) => <Day key={`${data.date}-${data.saved?.updated_at}`} data={data} />}</Loaded>
      <PastClosings openDay={setDay} />
    </Page>
  )
}

const Difference = ({ value }) => (value === 0 ? <Badge tone="good">Matches</Badge> : <Badge tone="bad">{value > 0 ? `${money(value)} extra` : `${money(-value)} short`}</Badge>)

function Day({ data }) {
  const { live, saved, carried } = data
  const save = useSave()
  const { toast, confirm } = useMessages()
  const [move, setMove] = useState(null)
  const { values, bind } = useForm({ opening_cash: String(live.opening_cash), actual_cash: saved ? String(saved.actual_cash) : '', note: saved?.note || '' })
  const opening = Number(values.opening_cash) || 0
  const expected = Math.round((opening + live.cash_sales - live.cash_expenses + live.adjustments) * 100) / 100
  const counted = values.actual_cash === '' ? null : Number(values.actual_cash)
  const difference = counted === null ? null : Math.round((counted - expected) * 100) / 100
  const line = (label, value, bold) => <div className={`flex justify-between gap-4 py-1.5 ${bold ? 'mt-1 border-t-2 border-cocoa pt-2 text-lg font-bold' : ''}`}><dt>{label}</dt><dd className="num font-semibold">{money(value)}</dd></div>
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3"><h2 className="text-lg font-bold">{longDate(data.date)}</h2>{saved ? <Badge tone="good">Closed {dateTime(saved.updated_at)}</Badge> : <Badge>Not closed yet</Badge>}</div>
      {data.changed_since_closing && <Notice>Sales, expenses or cash entries changed after you closed this day. Expected cash was {money(saved.expected_cash)} and is now {money(live.expected_cash)}. Check it and save again.</Notice>}
      <div className="grid items-start gap-5 md:grid-cols-2">
        <Card title="Cash">
          <Num label="Opening cash balance" prefix="₹" {...bind('opening_cash')} error={save.error?.fields.opening_cash}
            hint={saved ? null : carried.from ? `Carried over from the closing on ${date(carried.from)}${carried.skipped_days ? ', plus the days you did not close' : ''}.` : 'Type the cash you started the day with.'} />
          <dl className="mt-3">
            {line('Cash sales', live.cash_sales)}{line('Less cash expenses', -live.cash_expenses)}{line('Cash added or withdrawn', live.adjustments)}{line('Expected closing cash', expected, true)}
          </dl>
          <div className="mt-4 border-t border-line pt-3">
            {data.adjustments.map((a) => (
              <div key={a.id} className="flex items-center justify-between gap-2"><span>{a.direction === 'added' ? 'Added' : 'Withdrawn'}{a.note && `, ${a.note}`}</span><span className="flex items-center"><span className="num font-semibold">{money(a.direction === 'added' ? a.amount : -a.amount)}</span>
                <IconButton label="Edit" icon={Pencil} size={17} className="hover:bg-cream" onClick={() => setMove(a)} /><IconButton label="Delete" icon={Trash2} size={17} className="hover:bg-cream" onClick={() => confirm({ title: 'Delete this cash entry?', text: `${money(a.amount)} ${a.direction}.`, path: `cash-adjustments/${a.id}/`, done: 'Cash entry deleted' })} /></span></div>
            ))}
            <Button small look="plain" icon={Plus} className="-ml-3 hover:bg-cream" onClick={() => setMove({})}>Cash added or withdrawn</Button>
          </div>
        </Card>
        <div className="space-y-5">
          <Card title="Count your cash">
            <form noValidate className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.run('closings/', { body: { date: data.date, opening_cash: opening, actual_cash: values.actual_cash, note: values.note } }, () => toast('Day closed')) }}>
              <Num label="Actual closing cash" prefix="₹" {...bind('actual_cash')} error={save.error?.fields.actual_cash && 'Type the cash you counted.'} />
              {difference !== null && <p className="flex items-center justify-between gap-2"><span className="font-semibold">Cash difference</span><Difference value={difference} /></p>}
              <Text label="Note (optional)" maxLength={255} {...bind('note')} />
              {save.error && <Notice tone="bad">{save.error.message}</Notice>}
              <Button type="submit" busy={save.busy} className="w-full">{saved ? 'Save closing again' : 'Close the day'}</Button>
            </form>
          </Card>
          <Card title="UPI"><dl>{line('UPI sales', live.upi_sales)}{line('Less UPI expenses', -live.upi_expenses)}{line('UPI net collection', live.upi_sales - live.upi_expenses, true)}</dl></Card>
        </div>
      </div>
      {move && <CashForm entry={move.id ? move : null} day={data.date} onClose={() => setMove(null)} />}
    </div>
  )
}

function CashForm({ entry, day, onClose }) {
  const save = useSave()
  const key = useRef(newKey())
  const { toast } = useMessages()
  const { values, set, bind } = useForm(entry || { date: day, direction: 'added', amount: '', note: '' })
  return (
    <FormSheet title="Cash added or withdrawn" onClose={onClose} save={save} action="Save"
      onSubmit={() => save.run(entry ? `cash-adjustments/${entry.id}/` : 'cash-adjustments/', { method: entry ? 'PATCH' : 'POST', body: entry ? values : { ...values, client_key: key.current } }, () => { toast('Cash entry saved'); onClose() })}>
      <Choice options={[['added', 'Added'], ['withdrawn', 'Withdrawn']]} value={values.direction} onChange={(v) => set('direction', v)} />
      <Num label="Amount" prefix="₹" {...bind('amount')} error={save.error?.fields.amount} />
      <Text label="Note (optional)" placeholder="Change from home, bank deposit" maxLength={255} {...bind('note')} />
      <p className="text-muted">This changes the cash in your box, not your profit.</p>
    </FormSheet>
  )
}

function PastClosings({ openDay }) {
  const [page, setPage] = useState(1)
  const query = useLoad(`closings/?page=${page}`)
  const { confirm } = useMessages()
  if (!query.data?.count) return null
  return (
    <section className="mt-8">
      <h2 className="mb-2 text-lg font-bold">Past closings</h2>
      <Records rows={query.data.results} onOpen={(r) => { openDay(r.date); window.scrollTo(0, 0) }}
        columns={[
          { label: 'Date', cell: (r) => <button type="button" className="num font-semibold underline decoration-line underline-offset-4" onClick={() => { openDay(r.date); window.scrollTo(0, 0) }}>{date(r.date)}</button> },
          { label: 'Opening', right: true, cell: (r) => money(r.opening_cash) }, { label: 'Expected', right: true, cell: (r) => money(r.expected_cash) }, { label: 'Counted', right: true, cell: (r) => money(r.actual_cash) },
          { label: 'Difference', right: true, cell: (r) => <Difference value={r.difference} /> }, { label: 'UPI net', right: true, cell: (r) => money(r.upi_sales - r.upi_expenses) },
        ]}
        phone={{ title: (r) => date(r.date), sub: (r) => <span className="num">Expected {money(r.expected_cash)}, UPI net {money(r.upi_sales - r.upi_expenses)}</span>, side: (r) => money(r.actual_cash), note: (r) => <Difference value={r.difference} /> }}
        actions={(r) => <IconButton label={`Delete closing for ${date(r.date)}`} icon={Trash2} size={18} onClick={() => confirm({ title: 'Delete this closing?', text: `The closing for ${date(r.date)} is removed. Your sales and expenses stay.`, path: `closings/${r.id}/`, done: 'Closing deleted' })} />} />
      <Pager page={page} setPage={setPage} count={query.data.count} />
    </section>
  )
}
