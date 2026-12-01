import { useContext } from 'react'
import { OrbitContext } from './OrbitContextInstance'

export function useOrbit() {
  const context = useContext(OrbitContext)
  if (!context) {
    throw new Error('useOrbit must be used inside OrbitProvider')
  }
  return context
}
