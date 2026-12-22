/**
 * Re-vérification 2FA avant une action sensible (« step-up »).
 *
 * Le serveur décide : s'il juge la preuve de second facteur trop ancienne, il répond
 * 403 `reverification_required` avec, dans `details`, l'indice standard Clerk.
 * On le transmet à `useReverification` (SDK Clerk) qui affiche SA fenêtre de
 * vérification (code TOTP / code de secours), puis on rejoue l'action avec un token
 * neuf portant la nouvelle preuve. Aucun code 2FA ne transite par notre application.
 *
 * Usage :
 *   const stepUp = useStepUp()
 *   useMutation({ mutationFn: () => stepUp(() => api.platformRevokeStaff(id)) })
 */
import { useAuth, useReverification } from '@clerk/react'
import { isReverificationCancelledError } from '@clerk/react/errors'
import { useCallback } from 'react'

import { ApiError } from './api/errors.js'

const DONE = Symbol('stepUpDone')

/** Vrai si `value` est l'indice de re-vérification reconnu par le SDK Clerk. */
export function isReverificationHint(value) {
  return value?.clerk_error?.type === 'forbidden' && value?.clerk_error?.reason === 'reverification-error'
}

export function useStepUp() {
  const { getToken } = useAuth()
  const enhanced = useReverification(async (action, state) => {
    // Seconde exécution = après la fenêtre Clerk : on force un token neuf.
    if (state.attempt++ > 0) await getToken({ skipCache: true })
    try {
      return { [DONE]: true, value: await action() }
    } catch (error) {
      if (error instanceof ApiError && error.code === 'reverification_required' && isReverificationHint(error.details)) {
        return error.details
      }
      throw error
    }
  })

  return useCallback(
    async (action) => {
      try {
        const result = await enhanced(action, { attempt: 0 })
        if (result?.[DONE]) return result.value
        // Toujours refusé après la fenêtre (ex. second facteur absent du compte).
        throw new ApiError(403, { code: 'reverification_required' })
      } catch (error) {
        if (isReverificationCancelledError(error)) throw new ApiError(0, { code: 'reverification_cancelled' })
        throw error
      }
    },
    [enhanced],
  )
}
