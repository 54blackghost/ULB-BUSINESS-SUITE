/**
 * Rôles de l'équipe ULB (console d'administration) — pour l'AFFICHAGE uniquement.
 * La règle qui fait foi est côté serveur (apps/platform/catalog.py) ; ce miroir sert
 * à ne pas proposer une action que le serveur refuserait.
 */
export const STAFF_ROLES = [
  { value: 'support', label: 'Support', description: 'Consultation des organisations et des utilisateurs.' },
  { value: 'admin', label: 'Administrateur', description: 'Gère les organisations, les offres, les comptes et le support.' },
  { value: 'owner', label: 'Propriétaire', description: "Contrôle total, y compris l'équipe ULB." },
]

const RANK = { owner: 100, admin: 80, support: 40 }

/** Un membre ne gère que des rôles strictement inférieurs au sien ; le Propriétaire gère tout. */
export const canManageRole = (actor, target) => actor === 'owner' || (RANK[actor] ?? 0) > (RANK[target] ?? 0)
