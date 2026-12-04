import { createContext, useContext, useEffect } from 'react'

export const SupportLauncherContext = createContext(null)

export function useSupportLauncher() {
  return useContext(SupportLauncherContext).openSupport
}

export function usePageSupportOrder(id, tracking) {
  const { setPageOrder } = useContext(SupportLauncherContext)
  useEffect(() => {
    if (!id) return
    // Called only with an order already loaded by the private order route.
    setPageOrder({ id, tracking })
    return () => setPageOrder(null)
  }, [id, tracking, setPageOrder])
}
