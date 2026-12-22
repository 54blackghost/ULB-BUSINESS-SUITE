// Applique le thème avant le premier rendu (évite le flash clair/sombre).
// Fichier externe et non inline : compatible avec une CSP stricte (pas de 'unsafe-inline').
try {
  const stored = localStorage.getItem('ulb.theme')
  const dark = stored ? stored === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches
  document.documentElement.classList.toggle('dark', dark)
} catch {
  /* stockage indisponible : thème clair par défaut */
}
