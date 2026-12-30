import { useQueryClient } from '@tanstack/react-query'
import { lazy, Suspense, useEffect, useState } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Button, Empty, Notice } from './components/ui'
import { api, setCsrf, whenSignedOut } from './lib/api'
import Closing from './pages/Closing'
import Expenses from './pages/Expenses'
import { IngredientUsage, Purchases, Stock } from './pages/Inventory'
import Login from './pages/Login'
import { Batches, DaySheet, WastageList } from './pages/Production'
import { ProductList, Recipes } from './pages/Products'
import { ReportList, ReportPage } from './pages/Reports'
import { EditSale, NewSale, SalesHistory } from './pages/Sales'
import Settings from './pages/Settings'

const Dashboard = lazy(() => import('./pages/Dashboard')) // charts are the heaviest part

export default function App() {
  const client = useQueryClient()
  const [user, setUser] = useState(undefined)
  const [problem, setProblem] = useState(null)

  const accept = (session) => { setCsrf(session.csrf); setUser(session.username ? session : null) }
  const start = () => { setProblem(null); api('session/').then(accept, setProblem) }
  useEffect(() => {
    whenSignedOut(() => { client.clear(); start() })
    start()
  }, []) // once

  if (problem) return <div className="mx-auto max-w-lg p-6"><Notice tone="bad" action={<Button small look="soft" onClick={start}>Try again</Button>}>{problem.message}</Notice></div>
  if (user === undefined) return null
  if (!user) return <Login onDone={(session) => { client.clear(); accept(session) }} />

  const signOut = async () => { accept(await api('logout/', { method: 'POST' })); client.clear() }

  return (
    <Suspense fallback={null}>
      <Routes>
        <Route element={<Layout user={user} signOut={signOut} />}>
          <Route index element={<Dashboard />} />
          <Route path="sales" element={<NewSale />} />
          <Route path="sales/history" element={<SalesHistory />} />
          <Route path="sales/edit/:id" element={<EditSale />} />
          <Route path="expenses" element={<Expenses />} />
          <Route path="products" element={<ProductList />} />
          <Route path="products/recipes" element={<Recipes />} />
          <Route path="inventory" element={<Stock />} />
          <Route path="inventory/purchases" element={<Purchases />} />
          <Route path="inventory/usage" element={<IngredientUsage />} />
          <Route path="production" element={<DaySheet />} />
          <Route path="production/batches" element={<Batches />} />
          <Route path="production/wastage" element={<WastageList />} />
          <Route path="closing" element={<Closing />} />
          <Route path="reports" element={<ReportList />} />
          <Route path="reports/:key" element={<ReportPage />} />
          <Route path="settings" element={<Navigate to="/settings/business" replace />} />
          <Route path="settings/:section" element={<Settings user={user} onUser={accept} signOut={signOut} />} />
          <Route path="*" element={<Empty title="This page doesn't exist">Use the menu to find what you need.</Empty>} />
        </Route>
      </Routes>
    </Suspense>
  )
}
