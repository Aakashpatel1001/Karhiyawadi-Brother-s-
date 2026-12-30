import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'

/** Load something. Pass null as the path to wait. */
export function useLoad(path, options = {}) {
  return useQuery({ queryKey: [path], queryFn: () => api(path), enabled: path !== null, placeholderData: keepPreviousData, ...options })
}

export function params(values) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(values)) if (value !== '' && value !== null && value !== undefined) search.set(key, value)
  return search.toString()
}

/**
 * Run a save. A second tap while one is running is ignored, and every number on
 * screen is reloaded afterwards.
 */
export function useSave() {
  const client = useQueryClient()
  const running = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const run = useCallback(async (path, options, onDone) => {
    if (running.current) return
    running.current = true
    setBusy(true)
    setError(null)
    try {
      const result = await api(path, { method: 'POST', ...options })
      client.invalidateQueries()
      onDone?.(result)
    } catch (e) {
      setError(e)
    } finally {
      running.current = false
      setBusy(false)
    }
  }, [client])
  return { run, busy, error, setError }
}

export function useForm(initial) {
  const [values, setValues] = useState(initial)
  const set = (name, value) => setValues((v) => ({ ...v, [name]: value }))
  const bind = (name) => ({ value: values[name] ?? '', onChange: (e) => set(name, e.target.value) })
  return { values, set, bind, setValues }
}

export function useDebounced(value, wait = 300) {
  const [slow, setSlow] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(value), wait)
    return () => clearTimeout(timer)
  }, [value, wait])
  return slow
}

/** Remembers a half-made bill if the page is closed. Works without storage too. */
export function useDraft(key, initial) {
  const [value, setValue] = useState(() => {
    try { return JSON.parse(localStorage.getItem(key)) ?? initial } catch { return initial }
  })
  useEffect(() => { try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* storage is off */ } }, [key, value])
  return [value, setValue]
}
