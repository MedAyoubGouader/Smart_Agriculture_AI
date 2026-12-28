import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth.js'
import BulleAssistant from './BulleAssistant.jsx'
import { Icone } from './icones.jsx'
import PanneauExploitation from './PanneauExploitation.jsx'
import { libellePrevision, useCampagne } from './predictions.js'
import './espace.css'

// Navigation selon le rôle. La carte reste la page d'accueil (mode prévision une fois connecté).
const NAVIGATION = {
  // Maquette « App » : espace de l'agriculteur.
  agriculteur: [
    ['Tableau de bord', '/espace', 'tableau'],
    ['Carte', '/', 'carte'],
    ['Mes exploitations', '/espace/exploitations', 'ferme'],
    ['Prédictions', '/espace/predictions', 'courbe'],
    ['Comparer', '/espace/comparer', 'comparer'],
    ['Planning', '/espace/planning', 'calendrier'],
    ['Assistant', '/espace/assistant', 'etincelle'],
    ['Profil', '/espace/profil', 'profil'],
  ],
  // L'administrateur gère la plateforme : il n'a pas d'exploitations.
  admin: [
    ['Tableau de bord', '/espace', 'tableau'],
    ['Carte', '/', 'carte'],
    ['Utilisateurs', '/espace/utilisateurs', 'groupe'],
    ['Modèles et prédictions', '/espace/modeles', 'courbe'],
    ['Profil', '/espace/profil', 'profil'],
  ],
}

function Logo() {
  return (
    <span className="logo" aria-hidden="true">
      <span />
    </span>
  )
}

export default function MiseEnPage() {
  const { utilisateur, deconnexion } = useAuth()
  const navigate = useNavigate()
  const campagne = useCampagne()
  // Panneau « Nouvelle exploitation » / « Modifier » : partagé par le tableau de bord et la liste.
  const [panneau, setPanneau] = useState(null) // null | { exploitation?: {...} }
  // Incrémenté après chaque enregistrement : les pages rechargent leurs données.
  const [version, setVersion] = useState(0)
  const [toast, setToast] = useState('')
  const minuterie = useRef(null)

  const notifier = useCallback((texte) => {
    setToast(texte)
    clearTimeout(minuterie.current)
    minuterie.current = setTimeout(() => setToast(''), 2800)
  }, [])
  useEffect(() => () => clearTimeout(minuterie.current), [])

  const ouvrirPanneau = useCallback((exploitation = null) => setPanneau({ exploitation }), [])
  const fermerPanneau = useCallback(() => setPanneau(null), [])
  // Proposition acceptée dans la bulle de l'assistant : les pages rechargent leur planning.
  const planningModifie = useCallback(() => setVersion((v) => v + 1), [])

  function apresEnregistrement(message, versListe) {
    setPanneau(null)
    setVersion((v) => v + 1)
    notifier(message)
    if (versListe) navigate('/espace/exploitations')
  }

  async function seDeconnecter() {
    await deconnexion()
    navigate('/', { replace: true })
  }

  const prenom = utilisateur.first_name || utilisateur.username
  const nomComplet = [utilisateur.first_name, utilisateur.last_name].filter(Boolean).join(' ') || utilisateur.username
  const initiales = ((utilisateur.first_name?.[0] ?? utilisateur.username[0]) + (utilisateur.last_name?.[0] ?? '')).toUpperCase()

  const estAdmin = utilisateur.role === 'admin'
  const liens = (classe) =>
    NAVIGATION[estAdmin ? 'admin' : 'agriculteur'].map(([libelle, chemin, icone]) => (
      <NavLink key={chemin} to={chemin} end={chemin === '/espace'} title={libelle} className={({ isActive }) => `${classe}${isActive && chemin !== '/' ? ' actif' : ''}`}>
        <Icone nom={icone} />
        <span>{libelle}</span>
      </NavLink>
    ))

  return (
    <div className="ap">
      <nav className="lat" aria-label="Navigation principale">
        <div className="lat-marque">
          <Logo />
          <span className="lat-texte">Smart Agriculture AI</span>
        </div>
        <div className="lat-liens">{liens('lat-lien')}</div>
        <div className="lat-espace" />
        <div className="lat-note lat-texte">
          <b>{estAdmin ? 'Administration' : `Prévisions ${libellePrevision(campagne)}`}</b>
          {estAdmin
            ? 'Prévisions et scores importés depuis les fichiers des modèles (data/modelling).'
            : 'Estimations de modèles statistiques, non des garanties.'}
        </div>
        <button type="button" className="lat-compte" onClick={seDeconnecter} title="Se déconnecter">
          <span className="avatar">{initiales}</span>
          <span className="lat-texte">
            <b>{nomComplet}</b>
            <small>{estAdmin ? 'Administrateur · ' : ''}Se déconnecter</small>
          </span>
        </button>
      </nav>

      <main className="ap-main">
        <header className="mob">
          <div className="mob-haut">
            <Logo />
            <b>Smart Agriculture AI</b>
            <span className="flex" />
            <button type="button" className="avatar" onClick={seDeconnecter} title="Se déconnecter">{initiales}</button>
          </div>
          <div className="mob-liens">{liens('mob-lien')}</div>
        </header>
        <Outlet context={{ ouvrirPanneau, version, notifier, prenom }} />
      </main>

      {panneau && (
        <PanneauExploitation
          exploitation={panneau.exploitation}
          onFermer={fermerPanneau}
          onEnregistre={apresEnregistrement}
        />
      )}
      {!estAdmin && <BulleAssistant prenom={prenom} notifier={notifier} onPlanningModifie={planningModifie} />}
      {toast && (
        <div className="toast-ap" role="status">
          <Icone nom="coche" taille={16} epaisseur={2.2} />
          {toast}
        </div>
      )}
    </div>
  )
}
