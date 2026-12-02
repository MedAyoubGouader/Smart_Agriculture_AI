import { Link } from 'react-router-dom'
import { Icone } from './icones.jsx'

// Rubriques de l'espace pas encore développées (prédictions, comparer, planning, profil).
export default function PasEncore({ titre }) {
  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex"><h1>{titre}</h1></div>
      </div>
      <div className="carte-ap sec-vide avec-icone grand">
        <span className="vignette"><Icone nom="info" taille={22} epaisseur={1.4} /></span>
        <p>
          <b>Pas encore traité</b>
          Cette rubrique sera développée dans une prochaine étape. <Link to="/espace" className="lien-ap">Retour au tableau de bord</Link>
        </p>
      </div>
    </div>
  )
}
