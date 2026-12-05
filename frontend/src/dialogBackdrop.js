// A native dialog retargets backdrop clicks to itself. Check geometry so
// clicks on its own padding, scrollbars, and contents still stay inside.
export function isBackdropEvent({target, currentTarget, clientX, clientY}) {
  if (target !== currentTarget) return false
  const {left, right, top, bottom} = currentTarget.getBoundingClientRect()
  return clientX < left || clientX >= right || clientY < top || clientY >= bottom
}
