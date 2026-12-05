import { useRef } from 'react'
import { isBackdropEvent } from './dialogBackdrop.js'
import './sliding-dialog.css'

export function useBackdropDismiss() {
  const startedOutside = useRef(false)
  return {
    'data-sliding-dialog': '',
    onPointerDown(event) {
      startedOutside.current = event.button === 0 && isBackdropEvent(event)
    },
    onPointerCancel() {
      startedOutside.current = false
    },
    onClick(event) {
      const dismiss = startedOutside.current && isBackdropEvent(event)
      startedOutside.current = false
      if (dismiss) event.currentTarget.close()
    },
  }
}
