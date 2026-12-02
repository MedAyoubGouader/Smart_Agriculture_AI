import { Navigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth.js'

// Rubrique réservée à un rôle : sinon retour au tableau de bord (l'API refuse aussi l'accès : 403).
export function RoleRequis({ role, children }) {
  const { utilisateur } = useAuth()
  return utilisateur.role === role ? children : <Navigate to="/espace" replace />
}

// Même adresse, contenu différent selon le rôle (ex. tableau de bord agriculteur / administrateur).
export function SelonRole({ admin, agriculteur }) {
  const { utilisateur } = useAuth()
  return utilisateur.role === 'admin' ? admin : agriculteur
}
