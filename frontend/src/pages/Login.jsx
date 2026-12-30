import { useState } from 'react'
import { Button, Notice, Text } from '../components/ui'
import { api } from '../lib/api'

export default function Login({ onDone }) {
  const [form, setForm] = useState({ username: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    try { onDone(await api('login/', { method: 'POST', body: form })) } catch (problem) {
      setError(problem.status === 429 ? 'Too many tries. Wait a minute, then try again.' : problem.message)
      setBusy(false)
    }
  }
  const bind = (name) => ({ value: form[name], onChange: (e) => setForm({ ...form, [name]: e.target.value }) })
  return (
    <main className="flex min-h-dvh flex-col bg-cocoa">
      <div className="awning" aria-hidden />
      <div className="grid flex-1 content-center justify-items-center px-5 py-10">
        <h1 className="mb-6 text-center text-4xl font-extrabold text-cream sm:text-5xl">Kathiyawadi Brothers</h1>
        <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-3xl bg-cream p-6">
          <Text label="Username" autoComplete="username" autoCapitalize="none" required {...bind('username')} />
          <Text label="Password" type="password" autoComplete="current-password" required {...bind('password')} />
          {error && <Notice tone="bad">{error}</Notice>}
          <Button type="submit" busy={busy} className="w-full">Log in</Button>
        </form>
      </div>
    </main>
  )
}
