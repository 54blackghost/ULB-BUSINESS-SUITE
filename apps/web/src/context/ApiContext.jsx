/**
 * Fournit le client API authentifié à toute l'application.
 * Le token est demandé à Clerk à chaque requête : Clerk gère son cycle de vie
 * (durée courte, rafraîchissement automatique). Nous ne le stockons nulle part.
 */
import { useAuth } from '@clerk/react'
import { createContext, useContext, useMemo } from 'react'

import { createApiClient } from '../lib/api/client.js'
import { buildEndpoints } from '../lib/api/endpoints.js'
import { config } from '../lib/config.js'

const ApiContext = createContext(null)

export function ApiProvider({ children }) {
  const { getToken } = useAuth()
  // getToken est stable côté Clerk : le client n'est recréé que si la session change.
  const endpoints = useMemo(
    () => buildEndpoints(createApiClient({ baseUrl: config.apiUrl, getToken })),
    [getToken],
  )

  return <ApiContext.Provider value={endpoints}>{children}</ApiContext.Provider>
}

export function useApi() {
  const value = useContext(ApiContext)
  if (!value) throw new Error('useApi doit être utilisé dans <ApiProvider>')
  return value
}
