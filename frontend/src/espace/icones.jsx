import { TRACES } from './traces.js'

// Icône de l'espace connecté : `nom` (voir traces.js) ou tracé `d` direct.
export function Icone({ d, nom, taille = 20, epaisseur = 1.5, className }) {
  return (
    <svg
      className={className} width={taille} height={taille} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={epaisseur} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ flex: 'none' }}
    >
      <path d={d ?? TRACES[nom]} />
    </svg>
  )
}
