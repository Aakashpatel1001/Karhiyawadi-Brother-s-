import {
  BookOpenCheck, ChartColumn, CookingPot, House, IndianRupee, LogOut, Menu, Package, Settings, ShoppingBasket, Store, Warehouse, X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { IconButton } from './ui'

const PAGES = [
  ['/', 'Dashboard', House], ['/sales', 'Sales', ShoppingBasket], ['/expenses', 'Expenses', IndianRupee],
  ['/products', 'Products', Package], ['/inventory', 'Inventory', Warehouse], ['/production', 'Production', CookingPot],
  ['/closing', 'Daily Closing', BookOpenCheck], ['/reports', 'Reports', ChartColumn], ['/settings', 'Settings', Settings],
]
const THUMB = [['/', 'Home', House], ['/expenses', 'Expenses', IndianRupee], ['/sales', 'Sell', ShoppingBasket], ['/closing', 'Closing', BookOpenCheck]]

function Brand({ user }) {
  return (
    <div className="flex items-center gap-2.5 px-4 pt-4 pb-3">
      <Store size={26} className="shrink-0 text-carrot" aria-hidden />
      <div className="min-w-0 leading-tight space-y-0.5"><p className="text-lg font-bold break-words">{user.business}</p><p className="truncate text-sm text-[#d9bfa3]">{user.instagram}</p></div>
    </div>
  )
}
function Links({ signOut, onGo }) {
  return (
    <nav aria-label="Main menu" className="flex min-h-0 flex-1 flex-col overflow-y-auto p-3">
      {PAGES.map(([to, label, Icon]) => (
        <NavLink key={to} to={to} end={to === '/'} onClick={onGo}
          className={({ isActive }) => `flex min-h-12 items-center gap-3 rounded-xl px-3 font-semibold ${isActive ? 'bg-cream text-cocoa [&_svg]:text-carrot-deep' : 'text-[#f1dfc6] hover:bg-cocoa-soft'}`}>
          <Icon size={21} aria-hidden />{label}
        </NavLink>
      ))}
      <button type="button" onClick={signOut} className="mt-auto flex min-h-12 items-center gap-3 rounded-xl px-3 font-semibold text-[#f1dfc6] hover:bg-cocoa-soft">
        <LogOut size={21} aria-hidden />Log out
      </button>
    </nav>
  )
}

function Drawer({ user, signOut, onClose }) {
  const ref = useRef(null)
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    document.body.style.overflow = 'hidden'
    return () => { dialog.close(); document.body.style.overflow = '' }
  }, [])
  return (
    <dialog ref={ref} aria-label="Menu" onCancel={(e) => { e.preventDefault(); onClose() }} onClick={(e) => e.target === ref.current && onClose()}
      className="drawer fixed inset-y-0 left-0 m-0 h-dvh max-h-none w-[min(19rem,85vw)] max-w-none bg-cocoa p-0 text-cream">
      <div className="flex h-full flex-col pb-[env(safe-area-inset-bottom)]">
        <div className="awning" aria-hidden />
        <div className="flex items-start justify-between">
          <Brand user={user} />
          <IconButton label="Close menu" icon={X} className="mt-3 mr-2 hover:bg-cocoa-soft" onClick={onClose} />
        </div>
        <Links signOut={signOut} onGo={onClose} />
      </div>
    </dialog>
  )
}

export default function Layout({ user, signOut }) {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => { setOpen(false); window.scrollTo(0, 0) }, [pathname])
  const thumb = 'flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[0.8125rem] font-semibold'
  return (
    <div className="lg:pl-60">
      <a href="#main" className="sr-only z-50 rounded-lg bg-cocoa px-4 py-3 text-cream focus:not-sr-only focus:fixed focus:top-2 focus:left-2">Skip to content</a>

      <aside className="fixed inset-y-0 left-0 hidden w-60 flex-col bg-cocoa text-cream lg:flex">
        <div className="awning" aria-hidden /><Brand user={user} /><Links signOut={signOut} />
      </aside>

      <header className="sticky top-0 z-20 flex items-center gap-1 bg-cocoa pt-[env(safe-area-inset-top)] pr-4 pl-1 text-cream lg:hidden">
        <IconButton label="Open menu" icon={Menu} size={24} className="size-13 hover:bg-cocoa-soft" onClick={() => setOpen(true)} />
        <p className="truncate text-lg font-bold">{user.business}</p>
      </header>

      <main id="main" tabIndex={-1} className="mx-auto max-w-6xl px-4 pt-5 pb-32 outline-none sm:px-6 lg:px-8 lg:pt-8 lg:pb-16"><Outlet /></main>

      <nav aria-label="Quick menu" className="fixed inset-x-0 bottom-0 z-20 flex border-t border-line bg-paper pb-[env(safe-area-inset-bottom)] lg:hidden">
        {THUMB.map(([to, label, Icon]) => (
          <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `${thumb} ${isActive ? 'text-carrot-deep' : 'text-muted'}`}>
            <Icon size={23} aria-hidden />{label}
          </NavLink>
        ))}
        <button type="button" className={`${thumb} text-muted`} onClick={() => setOpen(true)}><Menu size={23} aria-hidden />Menu</button>
      </nav>
      {open && <Drawer user={user} signOut={signOut} onClose={() => setOpen(false)} />}
    </div>
  )
}
