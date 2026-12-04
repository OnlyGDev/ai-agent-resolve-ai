import { useEffect, useState } from 'react'

const key = 'studio-shop-bag-v1'
const update = 'studio-shop-bag-changed'
const pendingKey = 'studio-shop-checkout-v1'
let memory = []
let pendingMemory = null

export function readBag() {
  try {
    const data = JSON.parse(localStorage.getItem(key) || '[]')
    if (!Array.isArray(data)) return []
    const seen = new Set()
    return data.filter((item) => {
      if (!item || typeof item.slug !== 'string' || !/^[a-z0-9_-]{1,50}$/.test(item.slug)
          || seen.has(item.slug) || !Number.isInteger(item.quantity) || item.quantity < 1 || item.quantity > 20) return false
      seen.add(item.slug)
      return true
    }).slice(0, 20)
  } catch { return memory }
}

function writeBag(bag) {
  memory = bag
  try { localStorage.setItem(key, JSON.stringify(bag)) } catch { /* In-memory fallback for this page. */ }
  window.dispatchEvent(new Event(update))
}

export function addToBag(slug) {
  const bag = readBag()
  const existing = bag.find((item) => item.slug === slug)
  if (existing?.quantity >= 20) return 'You can add up to 20 of this product.'
  if (!existing && bag.length >= 20) return 'Your bag can hold up to 20 different products.'
  writeBag(existing ? bag.map((item) => item.slug === slug ? { ...item, quantity: item.quantity + 1 } : item) : [...bag, { slug, quantity: 1 }])
  return 'Added to your bag.'
}

export function setBagQuantity(slug, quantity) {
  if (!Number.isInteger(quantity) || quantity < 0 || quantity > 20) return
  const bag = readBag()
  writeBag(quantity ? bag.map((item) => item.slug === slug ? { ...item, quantity } : item) : bag.filter((item) => item.slug !== slug))
}

export function removePurchased(items) {
  const counts = new Map(items.map(({slug, quantity}) => [slug, quantity]))
  writeBag(readBag().map((item) => ({ ...item, quantity: item.quantity - (counts.get(item.slug) ?? 0) })).filter((item) => item.quantity > 0))
}

export function readPendingOrder() {
  try {
    const value = JSON.parse(sessionStorage.getItem(pendingKey) || 'null')
    return value && typeof value.key === 'string' && Array.isArray(value.payload?.items) ? value : null
  } catch { return pendingMemory }
}

export function writePendingOrder(value) {
  pendingMemory = value
  try {
    if (value) sessionStorage.setItem(pendingKey, JSON.stringify(value))
    else sessionStorage.removeItem(pendingKey)
  } catch { /* In-memory fallback for this page. */ }
}

export function useBag() {
  const [items, setItems] = useState(readBag)
  useEffect(() => {
    const refresh = () => setItems(readBag())
    window.addEventListener(update, refresh)
    window.addEventListener('storage', refresh)
    window.addEventListener('pageshow', refresh)
    return () => {
      window.removeEventListener(update, refresh)
      window.removeEventListener('storage', refresh)
      window.removeEventListener('pageshow', refresh)
    }
  }, [])
  return items
}
