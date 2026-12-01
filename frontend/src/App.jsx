import { Navigate, Route, Routes } from 'react-router-dom'
import RouteProtegee from './auth/RouteProtegee.jsx'
import { useAuth } from './auth/useAuth.js'
import CartePublique from './carte/CartePublique.jsx'
import EspacePage from './pages/EspacePage.jsx'

// La carte est recréée quand on se connecte ou se déconnecte : elle démarre alors dans le bon mode
// (visiteur = historique seulement ; connecté = prévisions). On attend la vérification du jeton enregistré.
function Accueil() {
  const { utilisateur, chargement } = useAuth()
  if (chargement) return <div style={{ position: 'fixed', inset: 0, background: '#0b110e' }} aria-busy="true" />
  return <CartePublique key={utilisateur ? `connecte-${utilisateur.id}` : 'visiteur'} />
}

export default function App() {
  return (
    <Routes>
      {/* Accueil public = carte plein écran (maquette de design), sans compte.
          Connexion et inscription se font dans une fenêtre modale par-dessus la carte. */}
      <Route path="/" element={<Accueil />} />
      <Route path="/connexion" element={<Navigate to="/" replace state={{ auth: 'connexion' }} />} />
      <Route path="/inscription" element={<Navigate to="/" replace state={{ auth: 'inscription' }} />} />
      {/* Espace connecté : pas encore traité. */}
      <Route
        path="/espace"
        element={
          <RouteProtegee>
            <EspacePage />
          </RouteProtegee>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
