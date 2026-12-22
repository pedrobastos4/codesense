import { useSyncExternalStore } from 'react'

type Theme = 'dark' | 'light'
const KEY = 'codesense-theme'
const listeners = new Set<() => void>()

const read = (): Theme => (document.documentElement.dataset.theme === 'light' ? 'light' : 'dark')

export function applyStoredTheme() {
  document.documentElement.dataset.theme = localStorage.getItem(KEY) === 'light' ? 'light' : 'dark'
}

export function toggleTheme() {
  const next = read() === 'dark' ? 'light' : 'dark'
  document.documentElement.dataset.theme = next
  localStorage.setItem(KEY, next)
  listeners.forEach((notify) => notify())
}

export const useTheme = () =>
  useSyncExternalStore((notify) => {
    listeners.add(notify)
    return () => listeners.delete(notify)
  }, read)
