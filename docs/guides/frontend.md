# Guide du développeur frontend

## Pile

React 19 · JavaScript (ESM) · Vite · Tailwind CSS 4 · React Router · TanStack Query · Clerk · lucide-react.

## Organisation du code (`apps/web/src`)

| Dossier | Contenu |
|---|---|
| `lib/api/client.js` | Client HTTP sécurisé (ne pas utiliser `fetch` directement ailleurs) |
| `lib/api/endpoints.js` | **Seul** endroit où sont écrits les chemins d'API |
| `lib/api/errors.js` | `ApiError` + traduction des codes d'erreur métier |
| `context/` | `ApiProvider` (`useApi()`), `OrganizationProvider` (`useOrganization()`), thème |
| `components/ui/` | Design system : Button, Input, Select, Card, Badge, Modal, DataTable, StatCard, états vide / chargement / erreur |
| `components/layout/` | AppShell (sidebar, topbar, sélecteur d'organisation), gardes de navigation |
| `pages/` | Un fichier par écran, chargé à la demande |
| `pages/crm/` | Contacts, RelanceFX (pipeline, opportunités, relances, paramètres), TeamBox |
| `components/crm/` | Composants partagés : `ContactPicker`, `ContactFormModal` (gestion des doublons), `ContactLinks` |
| `components/layout/ModuleGate.jsx` | `ModuleGate`, `useUsableModules()` : écran explicatif si le logiciel n'est pas actif |
| `lib/crm.js` | Libellés des codes API, liens `tel:`/`mailto:`/`wa.me` assainis, utilitaires de dates |

## Récupérer des données

```jsx
const api = useApi()
const { orgId, can } = useOrganization()

const members = useQuery({
  queryKey: ['org', orgId, 'members'],          // toujours préfixer par ['org', orgId]
  queryFn: () => api.members(orgId),
  enabled: can('members.view'),                 // ne pas appeler une route interdite
})

const invite = useMutation({
  mutationFn: (data) => api.invite(orgId, data),
  onSuccess: () => queryClient.invalidateQueries({ queryKey: ['org', orgId] }),
})
// Erreurs : invite.error.userMessage (message), invite.error.fieldErrors (formulaire)
```

## Permissions dans l'UI

```jsx
<Can permission="members.invite"><Button>Inviter</Button></Can>

export default function Page() {
  return <RequirePermission permission="audit.view"><PageContent /></RequirePermission>
}
```

Placer les requêtes dans le composant *enfant* de `RequirePermission`, pour ne pas appeler l'API sans le droit. Rappel : c'est du confort d'affichage, la sécurité est côté serveur.

## Identité visuelle

| Jeton | Valeur | Classe Tailwind |
|---|---|---|
| Orange ULB | `#FFA500` | `brand-500` |
| Noir ULB | `#171717` | `ink-900` |
| Gris ULB | `#F5F5F5` | `ink-50` |
| Police | Inter | `font-sans` (défaut) |

Mode sombre : variantes `dark:` (classe `.dark` sur `<html>`). Tout nouveau composant doit être lisible dans les deux thèmes.

## Commandes

```powershell
cd apps\web
pnpm dev       # http://localhost:5173
pnpm test      # Vitest
pnpm lint      # ESLint (règles anti-XSS incluses)
pnpm build     # build de production dans dist/
pnpm preview   # sert dist/ avec les en-têtes de sécurité et la CSP
```

Règles de sécurité : [docs/security/frontend.md](../security/frontend.md).
