import { useContours } from './donnees.js'

// Petite carte SVG de la Tunisie : `couleurs` = { pcode: couleur } ; les autres gouvernorats en gris.
export default function MiniCarte({ couleurs = {}, defaut = '#E4E1D8', className }) {
  const contours = useContours()
  return (
    <svg className={className} viewBox="0 0 106 226" role="img" aria-label="Carte des gouvernorats">
      {contours?.map((g) => (
        <path key={g.pcode} d={g.d} fill={couleurs[g.pcode] ?? defaut} stroke="#fff" strokeWidth="0.6">
          <title>{g.nom}</title>
        </path>
      ))}
    </svg>
  )
}
