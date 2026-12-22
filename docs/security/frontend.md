# Sécurité du frontend web

## Règles

1. **Aucun secret dans le frontend.** Toute variable `VITE_*` est publique. Seules `VITE_API_URL` et `VITE_CLERK_PUBLISHABLE_KEY` existent. [src/lib/config.js](../../apps/web/src/lib/config.js) bloque le démarrage si une clé `sk_…` y est placée.
2. **Le frontend n'est pas une barrière de sécurité.** Les permissions reçues de l'API servent uniquement à masquer des boutons. Tout est revérifié côté serveur.
3. **Pas d'injection HTML.** React échappe tout le texte. ESLint interdit `dangerouslySetInnerHTML`, `innerHTML`, `document.write`, `eval`.
4. **Le token Clerk n'est jamais stocké par notre code.** Il est demandé à Clerk à chaque requête et envoyé uniquement en en-tête.

## Client HTTP — [src/lib/api/client.js](../../apps/web/src/lib/api/client.js)

| Mesure | Pourquoi |
|---|---|
| Chemins relatifs obligatoires (`/…`, jamais `//…` ni `https://…`) | Le token ne peut pas partir vers un autre domaine |
| `credentials: 'omit'` | Aucun cookie envoyé à l'API |
| `redirect: 'error'` | Une redirection ne peut pas relayer le token |
| `cache: 'no-store'` | Pas de données privées dans le cache navigateur |
| Délai max 15 s | Pas de requête pendante indéfiniment |
| Un seul nouvel essai sur 401 avec token rafraîchi | Résilience sans boucle infinie |
| Identifiants validés (UUID, slug) avant insertion dans l'URL | Pas d'injection de chemin |

## Redirections et liens

- `safeInternalPath()` n'accepte que des chemins internes (`/…`) : pas de redirection ouverte après connexion.
- Les liens de notification ne sont suivis que s'ils sont internes.
- Les avatars / logos ne sont affichés qu'en `https://`, avec `referrerPolicy="no-referrer"`.

## Content-Security-Policy

Générée dans [vite.config.js](../../apps/web/vite.config.js) à partir des variables d'environnement, appliquée par `pnpm preview`. **À reproduire à l'identique chez l'hébergeur de production** :

```
default-src 'self';
script-src 'self' https://<frontend-api-clerk> https://challenges.cloudflare.com;
connect-src 'self' https://<api> https://<frontend-api-clerk>;
img-src 'self' data: https://img.clerk.com;
style-src 'self' 'unsafe-inline';
font-src 'self' data:;
frame-src https://challenges.cloudflare.com;
worker-src 'self' blob:;
object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'
```

Plus : `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, HSTS.

`style-src 'unsafe-inline'` est exigé par les composants Clerk. Aucun script inline n'est utilisé (le thème est appliqué par `src/theme-init.js`, fichier externe).

## Stockage navigateur

| Clé | Contenu | Sensible ? |
|---|---|---|
| `localStorage['ulb.theme']` | `light` / `dark` | Non |
| `localStorage['ulb.activeOrganization']` | UUID de l'organisation active | Non (revalidé contre la liste serveur) |
| `sessionStorage['ulb.pendingInvitation']` | Token d'invitation, le temps de la connexion | Oui, à courte durée : effacé à l'acceptation ou en cas d'échec |

La session Clerk est gérée par Clerk lui-même.

## Logiciels (Contacts, RelanceFX, TeamBox)

- Les coordonnées saisies par les utilisateurs ne deviennent des liens qu'après nettoyage
  ([lib/crm.js](../../apps/web/src/lib/crm.js)) : seuls `tel:`, `mailto:` et `https://wa.me/` sont
  produits, à partir de chiffres ou d'un e-mail au format strict. Une valeur piégée
  (`javascript:…`) est affichée comme texte, jamais comme lien (tests dans `crm.test.js`).
- Les messages TeamBox et les notes sont rendus comme texte par React (`whitespace-pre-wrap`), jamais
  comme HTML.
- Tout identifiant issu de l'URL (`/apps/relancefx/leads/:id`, `/apps/teambox/:id`) est validé
  comme UUID par `endpoints.js` avant toute requête.
- `ModuleGate` et la section « Mes logiciels » ne sont qu'un confort d'affichage : l'API refuse
  d'elle-même un logiciel inactif (`403 module_inactive`).
