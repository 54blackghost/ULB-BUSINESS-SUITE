/** Petits hooks utilitaires. */
import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { useApi } from '../context/ApiContext.jsx'

/** Valeur retardée (recherche au fil de la frappe sans saturer l'API). */
export function useDebouncedValue(value, delay = 300) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return debounced
}

/** Utilisateur courant (profil ULB). */
export function useMe() {
  const api = useApi()
  return useQuery({ queryKey: ['me', 'profile'], queryFn: api.me, staleTime: 5 * 60_000 })
}
