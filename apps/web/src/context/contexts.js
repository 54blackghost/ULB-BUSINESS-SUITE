/**
 * Objets de contexte React de l'application, isolés dans un module sans composant.
 *
 * Pourquoi un fichier à part : les fichiers *Context.jsx exportent à la fois un
 * composant (Provider) et un hook. Le rechargement à chaud (Fast Refresh) de Vite
 * ré-exécute alors tout le module à chaque modification, ce qui recréait l'objet
 * de contexte : le Provider déjà monté fournissait l'ancien, les pages lisaient le
 * nouveau, d'où l'erreur « useX doit être utilisé dans <XProvider> ».
 * Ici, les objets ne sont créés qu'une fois et gardent leur identité.
 *
 * Ne pas importer directement dans les pages : passer par useApi, useOrganization, useTheme.
 */
import { createContext } from 'react'

export const ApiContext = createContext(null)
export const OrganizationContext = createContext(null)
export const ThemeContext = createContext(null)
