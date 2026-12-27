import { Navigate, Route, Routes } from 'react-router-dom'
import Assistant from './espace/Assistant.jsx'
import RouteProtegee from './auth/RouteProtegee.jsx'
import { useAuth } from './auth/useAuth.js'
import CartePublique from './carte/CartePublique.jsx'
import Comparer from './espace/Comparer.jsx'
import Exploitations from './espace/Exploitations.jsx'
import MiseEnPage from './espace/MiseEnPage.jsx'
import Modeles from './espace/Modeles.jsx'
import Planning from './espace/Planning.jsx'
import Predictions from './espace/Predictions.jsx'
import Profil from './espace/Profil.jsx'
import { RoleRequis, SelonRole } from './espace/SelonRole.jsx'
import TableauDeBord from './espace/TableauDeBord.jsx'
import TableauDeBordAdmin from './espace/TableauDeBordAdmin.jsx'
import Utilisateurs from './espace/Utilisateurs.jsx'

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
      {/* Espace connecté (maquette « App », thème clair) : barre latérale + rubriques selon le rôle. */}
      <Route
        path="/espace"
        element={
          <RouteProtegee>
            <MiseEnPage />
          </RouteProtegee>
        }
      >
        <Route index element={<SelonRole agriculteur={<TableauDeBord />} admin={<TableauDeBordAdmin />} />} />
        <Route path="profil" element={<Profil />} />
        {/* Agriculteur */}
        <Route path="exploitations" element={<RoleRequis role="agriculteur"><Exploitations /></RoleRequis>} />
        <Route path="predictions" element={<RoleRequis role="agriculteur"><Predictions /></RoleRequis>} />
        <Route path="comparer" element={<RoleRequis role="agriculteur"><Comparer /></RoleRequis>} />
        <Route path="planning" element={<RoleRequis role="agriculteur"><Planning /></RoleRequis>} />
        <Route path="assistant" element={<RoleRequis role="agriculteur"><Assistant /></RoleRequis>} />
        <Route path="assistant/:id" element={<RoleRequis role="agriculteur"><Assistant /></RoleRequis>} />
        {/* Administrateur : gestion de la plateforme */}
        <Route path="utilisateurs" element={<RoleRequis role="admin"><Utilisateurs /></RoleRequis>} />
        <Route path="modeles" element={<RoleRequis role="admin"><Modeles /></RoleRequis>} />
        <Route path="*" element={<Navigate to="/espace" replace />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
