import { AlertTriangle, Camera, ChevronLeft, ChevronRight, LoaderCircle, Minus, Plus, X } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useId, useRef, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { METHODS, PRESETS, presetRange, rangeText, today } from '../lib/format'
import { useSave } from '../lib/hooks'

const cx = (...parts) => parts.filter(Boolean).join(' ')

/* ---------- Buttons ---------- */

const LOOKS = {
  primary: 'bg-carrot-deep text-white hover:bg-[#9f420a]',
  dark: 'bg-cocoa text-cream hover:bg-cocoa-soft',
  soft: 'bg-beige text-cocoa border border-line hover:bg-[#ecd9bd]',
  plain: 'text-carrot-deep hover:bg-beige',
  danger: 'bg-bad text-white hover:bg-[#8b2115]',
}
export function Button({ look = 'primary', small, busy, icon: Icon, className, children, ...rest }) {
  return (
    <button type="button" disabled={busy || rest.disabled} {...rest}
      className={cx('inline-flex items-center justify-center gap-2 rounded-full font-semibold whitespace-nowrap transition-colors disabled:opacity-55',
        small ? 'min-h-10 px-4 text-[0.9375rem]' : 'min-h-12 px-6', LOOKS[look], className)}>
      {busy ? <LoaderCircle size={18} className="animate-spin" aria-hidden /> : Icon && <Icon size={18} aria-hidden />}
      {children}
    </button>
  )
}
export function IconButton({ label, icon: Icon, className, size = 20, ...rest }) {
  return (
    <button type="button" aria-label={label} title={label} {...rest}
      className={cx('grid size-11 shrink-0 place-items-center rounded-full hover:bg-beige disabled:opacity-40', className)}>
      <Icon size={size} aria-hidden />
    </button>
  )
}

/* ---------- Page parts ---------- */

export function Page({ title, action, tabs, children }) {
  const { pathname } = useLocation()
  const tabBar = useRef(null)
  useEffect(() => { document.title = `${title} | Kathiyawadi Brothers` }, [title])
  useEffect(() => { // bring the open tab into view on a narrow screen
    const bar = tabBar.current
    const open = bar?.querySelector('[aria-current]')
    if (open) bar.scrollLeft = open.offsetLeft - bar.offsetLeft - 24
  }, [pathname])
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-[1.75rem] leading-tight font-bold">{title}</h1>
        {action}
      </div>
      {tabs && (
        <nav ref={tabBar} aria-label={`${title} sections`} className="-mx-4 mb-5 flex gap-1 overflow-x-auto border-b border-line px-4 sm:mx-0 sm:px-0">
          {tabs.map(([to, label]) => (
            <NavLink key={to} to={to} end className={({ isActive }) => cx('-mb-px border-b-3 px-3.5 py-2.5 font-semibold whitespace-nowrap',
              isActive ? 'border-carrot text-cocoa' : 'border-transparent text-muted hover:text-cocoa')}>{label}</NavLink>
          ))}
        </nav>
      )}
      {children}
    </>
  )
}
export function Card({ title, side, className, children }) {
  return (
    <section className={cx('rounded-2xl bg-beige p-4 sm:p-5', className)}>
      {title && <div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h2 className="text-lg font-bold">{title}</h2>{side}</div>}
      {children}
    </section>
  )
}
export function Notice({ tone = 'warn', children, action }) {
  return (
    <div role={tone === 'bad' ? 'alert' : 'status'} className={cx('flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl px-4 py-3',
      tone === 'bad' ? 'bg-[#f8ddd5] text-[#7d1d12]' : tone === 'good' ? 'bg-[#dcecd9] text-[#0b4f33]' : 'bg-warn text-[#5c3405]')}>
      {tone !== 'good' && <AlertTriangle size={20} className="shrink-0" aria-hidden />}
      <div className="min-w-0 flex-1 basis-48">{children}</div>
      {action}
    </div>
  )
}
export function Empty({ title, children, action }) {
  return (
    <div className="rounded-2xl border border-dashed border-[#cdb28d] px-5 py-10 text-center">
      <p className="text-lg font-semibold">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-md text-muted">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
/** Loading, error, or the content. */
export function Loaded({ query, children }) {
  if (query.data !== undefined && !(query.isError && !query.data)) {
    return <div className={cx('transition-opacity', query.isPlaceholderData && 'opacity-60')}>{children(query.data)}</div>
  }
  if (query.isError) return <Notice tone="bad" action={<Button small look="soft" onClick={() => query.refetch()}>Try again</Button>}>{query.error.message}</Notice>
  return <div className="grid min-h-40 place-items-center text-muted" role="status"><LoaderCircle className="animate-spin" aria-hidden /><span className="sr-only">Loading</span></div>
}
export function Badge({ tone, children }) {
  const looks = { bad: 'bg-[#f8ddd5] text-[#7d1d12]', good: 'bg-[#dcecd9] text-[#0b4f33]', warn: 'bg-warn text-[#5c3405]' }
  return <span className={cx('inline-block rounded-full px-2.5 py-0.5 text-sm font-semibold whitespace-nowrap', looks[tone] || 'bg-[#eadabf] text-cocoa')}>{children}</span>
}
export const Paid = ({ by }) => <span className="inline-flex items-center gap-1.5 whitespace-nowrap"><i aria-hidden className={cx('size-2.5 rounded-full', by === 'cash' ? 'bg-chart-cash' : 'bg-chart-upi')} />{METHODS[by]}</span>

/* ---------- Forms ---------- */

export function Field({ label, hint, error, children, className }) {
  const id = useId()
  const message = Array.isArray(error) ? error[0] : typeof error === 'string' ? error : null
  const control = typeof children === 'function'
    ? children({ id, 'aria-invalid': !!message || undefined, 'aria-describedby': hint || message ? `${id}-help` : undefined })
    : children
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block font-semibold">{label}</label>
      {control}
      {(message || hint) && <p id={`${id}-help`} className={cx('mt-1 text-[0.9375rem]', message ? 'font-medium text-bad' : 'text-muted')}>{message || hint}</p>}
    </div>
  )
}
export function Text({ label, hint, error, className, prefix, suffix, ...rest }) {
  return (
    <Field label={label} hint={hint} error={error} className={className}>
      {(a) => prefix || suffix ? (
        <div className="relative">
          {prefix && <span aria-hidden className="absolute top-1/2 left-3.5 -translate-y-1/2 text-muted">{prefix}</span>}
          <input {...a} {...rest} className={cx('field', prefix && 'pl-8', suffix && 'pr-16')} />
          {suffix && <span className="absolute top-1/2 right-3.5 -translate-y-1/2 text-muted">{suffix}</span>}
        </div>
      ) : <input {...a} {...rest} className="field" />}
    </Field>
  )
}
export const Num = (props) => <Text type="number" inputMode="decimal" step="any" min="0" onWheel={(e) => e.currentTarget.blur()} {...props} />
export function Select({ label, hint, error, className, children, ...rest }) {
  return <Field label={label} hint={hint} error={error} className={className}>{(a) => <select {...a} {...rest} className="field">{children}</select>}</Field>
}
export function Choice({ label, options, value, onChange, error, big }) {
  const name = useId()
  return (
    <fieldset>
      {label && <legend className="mb-1 font-semibold">{label}</legend>}
      <div className="flex gap-2">
        {options.map(([key, text]) => (
          <label key={key} className={cx('grid flex-1 cursor-pointer place-items-center rounded-xl border-2 px-3 text-center font-semibold has-focus-visible:outline-3 has-focus-visible:outline-carrot',
            big ? 'min-h-14 text-lg' : 'min-h-12', value === key ? 'border-cocoa bg-cocoa text-cream' : 'border-[#c9ae8a] bg-paper hover:bg-beige')}>
            <input type="radio" name={name} className="sr-only" checked={value === key} onChange={() => onChange(key)} />{text}
          </label>
        ))}
      </div>
      {error && <p className="mt-1 text-[0.9375rem] font-medium text-bad">{Array.isArray(error) ? 'Choose one.' : error}</p>}
    </fieldset>
  )
}
export const PayChoice = (props) => <Choice label="Paid by" options={Object.entries(METHODS)} {...props} />
export function Toggle({ label, hint, checked, onChange }) {
  const id = useId()
  return (
    <label htmlFor={id} className="flex cursor-pointer items-start gap-3 py-1">
      <input id={id} type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} className="peer sr-only" />
      <span aria-hidden className="relative mt-0.5 h-7 w-12 shrink-0 rounded-full bg-[#b99f7e] transition-colors peer-checked:bg-good peer-focus-visible:outline-3 peer-focus-visible:outline-carrot after:absolute after:top-1 after:left-1 after:size-5 after:rounded-full after:bg-white after:transition-transform peer-checked:after:translate-x-5" />
      <span><span className="font-semibold">{label}</span>{hint && <span className="block text-[0.9375rem] text-muted">{hint}</span>}</span>
    </label>
  )
}
export function Stepper({ value, onChange, step = 1, label }) {
  const n = Number(value) || 0
  const round = (x) => Math.round(x * 1000) / 1000
  const button = 'grid size-11 shrink-0 place-items-center rounded-full bg-cocoa text-cream hover:bg-cocoa-soft'
  return (
    <div className="flex items-center gap-1">
      <button type="button" className={button} aria-label={`One less ${label}`} onClick={() => onChange(Math.max(0, round(n - step)))}><Minus size={18} aria-hidden /></button>
      <input aria-label={`Quantity of ${label}`} type="number" inputMode="decimal" step="any" min="0" value={value} onChange={(e) => onChange(e.target.value)}
        onFocus={(e) => e.target.select()} onWheel={(e) => e.currentTarget.blur()} className="num h-11 w-14 rounded-lg border border-[#c9ae8a] bg-paper text-center text-lg font-bold" />
      <button type="button" className={button} aria-label={`One more ${label}`} onClick={() => onChange(round(n + step))}><Plus size={18} aria-hidden /></button>
    </div>
  )
}

/** Phone photos are large, so they are made smaller before sending. */
async function shrink(file) {
  try {
    const image = await createImageBitmap(file)
    const scale = Math.min(1, 1600 / Math.max(image.width, image.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(image.width * scale)
    canvas.height = Math.round(image.height * scale)
    const pen = canvas.getContext('2d')
    pen.fillStyle = '#fff'
    pen.fillRect(0, 0, canvas.width, canvas.height)
    pen.drawImage(image, 0, 0, canvas.width, canvas.height)
    return (await new Promise((done) => canvas.toBlob(done, 'image/jpeg', 0.82))) || file
  } catch { return file }
}
export function Photo({ label, value, onChange, error }) {
  const [preview, setPreview] = useState(null)
  useEffect(() => {
    if (!(value instanceof Blob)) { setPreview(value || null); return }
    const url = URL.createObjectURL(value)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [value])
  return (
    <Field label={label} error={error}>
      {(a) => (
        <div className="flex items-center gap-3">
          {preview && <img src={preview} alt="" className="size-16 rounded-lg border border-line object-cover" />}
          <label htmlFor={a.id} className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-dashed border-[#b99a72] bg-paper px-4 font-semibold hover:bg-beige has-focus-visible:outline-3 has-focus-visible:outline-carrot">
            <Camera size={18} aria-hidden /> {preview ? 'Change photo' : 'Add photo'}
            <input {...a} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only"
              onChange={async (e) => { const file = e.target.files[0]; e.target.value = ''; if (file) onChange(await shrink(file)) }} />
          </label>
          {preview && <Button small look="plain" onClick={() => onChange(null)}>Remove</Button>}
        </div>
      )}
    </Field>
  )
}

/* ---------- Sheets, confirmation, messages ---------- */

export function Sheet({ title, onClose, children, wide }) {
  const ref = useRef(null)
  const id = useId()
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    document.body.style.overflow = 'hidden'
    return () => { dialog.close(); document.body.style.overflow = '' }
  }, [])
  return (
    <dialog ref={ref} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); onClose() }}
      className={cx('sheet fixed inset-x-0 top-auto bottom-0 m-0 flex max-h-[92dvh] w-full max-w-none flex-col rounded-t-3xl bg-cream p-0 sm:inset-0 sm:m-auto sm:h-fit sm:rounded-3xl',
        wide ? 'sm:max-w-3xl' : 'sm:max-w-lg')}>
      <header className="flex items-center justify-between gap-3 border-b border-line py-2 pr-2 pl-5">
        <h2 id={id} className="text-xl font-bold">{title}</h2>
        <IconButton label="Close" icon={X} onClick={onClose} />
      </header>
      <div className="min-h-0 overflow-y-auto overscroll-contain px-5 pt-4 pb-[max(1.25rem,env(safe-area-inset-bottom))]">{children}</div>
    </dialog>
  )
}
export function FormSheet({ title, onClose, onSubmit, save, action = 'Save', wide, children, extra }) {
  return (
    <Sheet title={title} onClose={onClose} wide={wide}>
      <form noValidate onSubmit={(e) => { e.preventDefault(); onSubmit() }} className="space-y-4">
        {children}
        {save.error && <Notice tone="bad">{save.error.message}</Notice>}
        <div className="sticky -bottom-5 -mx-5 -mb-5 flex flex-wrap items-center justify-end gap-2 border-t border-line bg-cream px-5 py-3">
          {extra}
          <Button type="submit" busy={save.busy} className="flex-1 sm:flex-none">{action}</Button>
        </div>
      </form>
    </Sheet>
  )
}

const Messages = createContext(null)
export const useMessages = () => useContext(Messages)
export function MessageProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const [asking, setAsking] = useState(null)
  const toast = useCallback((text) => {
    const id = Math.random()
    setToasts([{ id, text }]) // only the newest, so messages never pile up
    setTimeout(() => setToasts((all) => all.filter((t) => t.id !== id)), 4000)
  }, [])
  return (
    <Messages.Provider value={{ toast, confirm: setAsking }}>
      {children}
      <div role="status" className="pointer-events-none fixed inset-x-4 top-4 z-50 flex flex-col items-center gap-2 lg:top-auto lg:bottom-6">
        {toasts.map((t) => <p key={t.id} className="sheet rounded-full bg-good px-5 py-3 font-semibold text-white shadow-lg">{t.text}</p>)}
      </div>
      {asking && <Confirm key={asking.path} {...asking} onClose={() => setAsking(null)} />}
    </Messages.Provider>
  )
}
/** confirm({ title, text, action, path, method, body, done, reason }) */
function Confirm({ title, text, action = 'Delete', path, method = 'DELETE', body, done, reason, onDone, onClose }) {
  const save = useSave()
  const { toast } = useMessages()
  const [why, setWhy] = useState('')
  return (
    <Sheet title={title} onClose={onClose}>
      <p>{text}</p>
      {reason && <Text label={reason} value={why} onChange={(e) => setWhy(e.target.value)} className="mt-4" maxLength={255} />}
      {save.error && <div className="mt-4"><Notice tone="bad">{save.error.message}</Notice></div>}
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <Button look="soft" onClick={onClose}>Keep it</Button>
        <Button look="danger" busy={save.busy} onClick={() => save.run(path, { method, body: reason ? { reason: why } : body }, () => { toast(done); onClose(); onDone?.() })}>{action}</Button>
      </div>
    </Sheet>
  )
}

/* ---------- Dates and lists ---------- */

export function useRange(start = 'today', customStart) {
  const [preset, setPreset] = useState(start)
  const [custom, setCustom] = useState(() => customStart || presetRange('week'))
  const range = preset === 'custom' ? custom : preset === 'all' ? { from: '', to: '' } : presetRange(preset)
  return { preset, setPreset, custom, setCustom, range }
}
export function RangePicker({ state, all }) {
  const { preset, setPreset, custom, setCustom, range } = state
  const options = all ? { all: 'All dates', ...PRESETS } : PRESETS
  const change = (key) => (e) => {
    const value = e.target.value
    if (!value) return
    const next = { ...custom, [key]: value }
    if (next.from > next.to) next[key === 'from' ? 'to' : 'from'] = value
    setCustom(next)
  }
  return (
    <div className="flex w-full flex-wrap items-end gap-2 sm:w-auto">
      <label className="min-w-0 flex-1 sm:flex-none"><span className="sr-only">Dates</span>
        <select className="field font-semibold sm:w-44" value={preset} onChange={(e) => setPreset(e.target.value)}>
          {Object.entries(options).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      {preset === 'custom' ? (
        <div className="flex w-full items-center gap-2 sm:w-auto">
          <input aria-label="From" type="date" className="field sm:w-40" max={today()} value={range.from} onChange={change('from')} />
          <span className="text-muted">to</span>
          <input aria-label="To" type="date" className="field sm:w-40" max={today()} value={range.to} onChange={change('to')} />
        </div>
      ) : preset !== 'all' && <span className="num self-center text-muted">{rangeText(range)}</span>}
    </div>
  )
}

/**
 * A table on wide screens and a tappable list on phones.
 * columns: { label, cell(row), right }   phone: { title, sub, side, note }
 */
export function Records({ rows, columns, phone, actions, dim, onOpen }) {
  return (
    <>
      <div className="hidden overflow-x-auto rounded-2xl border border-line bg-paper md:block">
        <table className="w-full text-left">
          <thead className="bg-beige"><tr>
            {columns.map((c) => <th key={c.label} scope="col" className={cx('px-3 py-2.5 font-semibold whitespace-nowrap first:pl-4', c.right && 'text-right')}>{c.label}</th>)}
            {actions && <th scope="col"><span className="sr-only">Actions</span></th>}
          </tr></thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id ?? row.product} className={cx('border-t border-line', dim?.(row) && 'text-muted')}>
                {columns.map((c) => <td key={c.label} className={cx('px-3 py-2.5 first:pl-4', c.right && 'num text-right whitespace-nowrap')}>{c.cell(row)}</td>)}
                {actions && <td className="py-1 pr-2 text-right whitespace-nowrap"><div className="inline-flex">{actions(row)}</div></td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-paper md:hidden">
        {rows.map((row) => (
          <li key={row.id ?? row.product} className={cx('px-4 py-3', dim?.(row) && 'text-muted')}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-semibold break-words">{onOpen ? <button type="button" className="text-left underline decoration-line underline-offset-4" onClick={() => onOpen(row)}>{phone.title(row)}</button> : phone.title(row)}</p>
                {phone.sub && <div className="text-[0.9375rem] text-muted">{phone.sub(row)}</div>}
              </div>
              <div className="num shrink-0 text-right font-bold">{phone.side(row)}{phone.note && <div className="text-[0.9375rem] font-normal text-muted">{phone.note(row)}</div>}</div>
            </div>
            {actions && <div className="-mr-2 -mb-1 flex justify-end">{actions(row)}</div>}
          </li>
        ))}
      </ul>
    </>
  )
}
export function Pager({ page, setPage, count, size = 25 }) {
  const pages = Math.ceil(count / size)
  if (pages < 2) return null
  return (
    <div className="mt-3 flex items-center justify-center gap-3">
      <IconButton label="Previous page" icon={ChevronLeft} disabled={page <= 1} onClick={() => setPage(page - 1)} />
      <span className="num">Page {page} of {pages}</span>
      <IconButton label="Next page" icon={ChevronRight} disabled={page >= pages} onClick={() => setPage(page + 1)} />
    </div>
  )
}
