import { useCallback, useRef, useState } from 'react'
import SupportAssistant from './SupportAssistant.jsx'
import './support-launcher.css'

import { SupportLauncherContext } from './supportLauncherContext.js'

export function SupportLauncherProvider({ children }) {
  const dialog = useRef(null)
  const [pageOrder, setPageOrder] = useState(null)
  const [order, setOrder] = useState(null)
  const openSupport = useCallback((specificOrder) => {
    setOrder(specificOrder ?? pageOrder)
    dialog.current?.showModal()
  }, [pageOrder])
  return <SupportLauncherContext.Provider value={{ openSupport, setPageOrder }}>
    {children}
    <button className="studio-global-help" type="button" aria-haspopup="dialog" onClick={() => openSupport()}>
      <span aria-hidden="true">✦</span> Get help
    </button>
    <SupportAssistant dialogRef={dialog} order={order}/>
  </SupportLauncherContext.Provider>
}
