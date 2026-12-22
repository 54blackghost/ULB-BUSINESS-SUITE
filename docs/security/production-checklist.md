# Checklist avant mise en production

À valider et signer avant chaque premier déploiement d'un environnement (staging, production).

## Configuration backend

- [ ] `DJANGO_SETTINGS_MODULE=config.settings.prod` (le démarrage échoue si la config est incomplète : c'est voulu)
- [ ] `DJANGO_SECRET_KEY` : 64+ caractères aléatoires, propre à l'environnement
- [ ] `DATABASE_URL` : PostgreSQL, utilisateur applicatif **non superutilisateur**, connexion TLS (`?sslmode=require`)
- [ ] `REDIS_URL` renseigné (rate limiting partagé entre instances)
- [ ] `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CLERK_AUTHORIZED_PARTIES`, `FRONTEND_URL` : domaines https exacts
- [ ] Clés Clerk de l'instance **de cet environnement** (jamais celles du dev)
- [ ] `CLERK_WEBHOOK_SECRET` configuré et webhook Clerk pointant vers `/api/v1/webhooks/clerk/`
- [ ] `TRUSTED_PROXY_COUNT` = nombre réel de reverse proxies
- [ ] `API_DOCS_ENABLED=false` (ou protégé), `ADMIN_ENABLED` désactivé ou chemin non devinable + accès restreint par IP
- [ ] Clerk : MFA activée (application d'authentification + codes de secours), tokens de session v2 ([mfa.md](mfa.md))
- [ ] `PLATFORM_MFA_MAX_AGE_MINUTES` / `PLATFORM_MFA_RECENT_MINUTES` revus ; `MFA_REQUIRED_FOR_ALL` décidé
- [ ] Backend email transactionnel réel (`EMAIL_BACKEND`) avec SPF / DKIM / DMARC

## Base de données

- [ ] `python manage.py migrate` puis `python manage.py bootstrap_core`
- [ ] Premier Propriétaire de la console : `python manage.py platform_owner --email …` (compte avec 2FA active)
- [ ] `REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM <utilisateur_applicatif>;`
- [ ] Sauvegardes automatiques chiffrées + **test de restauration réalisé et daté**
- [ ] Worker outbox en service : `python manage.py process_outbox --loop` (supervisé, redémarrage auto)

## Frontend

- [ ] `pnpm build` avec `VITE_API_URL` en https et `VITE_CLERK_PUBLISHABLE_KEY=pk_live_…`
- [ ] En-têtes de sécurité et CSP configurés chez l'hébergeur ([frontend.md](frontend.md))
- [ ] Toute route renvoie `index.html` (SPA) sauf `/assets/*`

## Vérifications

- [ ] `pytest` et `pnpm test` verts sur la version déployée
- [ ] `pip-audit -r requirements.txt` et `pnpm audit --prod` sans vulnérabilité haute non traitée
- [ ] Test manuel : un utilisateur d'une entreprise A ne voit rien de l'entreprise B
- [ ] Test manuel : `/platform` renvoie 404 à un client, et exige la 2FA de chaque membre de l'équipe ULB
- [ ] Revue de l'équipe ULB (Console > Équipe ULB) : seuls les accès nécessaires sont actifs
- [ ] https://securityheaders.com et https://observatory.mozilla.org : note A minimum
- [ ] Politique de confidentialité, CGU, politique de conservation, procédure d'incident publiées
