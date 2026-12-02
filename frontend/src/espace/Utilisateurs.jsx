import { useEffect, useRef, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import { erreursDeChamps } from '../api/client.js'
import { useAuth } from '../auth/useAuth.js'
import { modifierUtilisateur, useUtilisateurs } from './donnees.js'
import { depuis, fmtHa, pluriel } from './format.js'
import { Icone } from './icones.jsx'

const nomComplet = (u) => [u.first_name, u.last_name].filter(Boolean).join(' ') || u.username
const initiales = (u) => ((u.first_name?.[0] ?? u.username[0]) + (u.last_name?.[0] ?? '')).toUpperCase()
const dateCourte = (iso) => new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })

// Action sensible en deux clics : le premier arme le bouton (« Confirmer ? »), le second l'exécute.
function BoutonConfirme({ libelle, confirmation, onConfirme, danger, disabled, titre }) {
  const [arme, setArme] = useState(false)
  const minuterie = useRef(null)
  useEffect(() => () => clearTimeout(minuterie.current), [])
  function clic() {
    if (arme) {
      clearTimeout(minuterie.current)
      setArme(false)
      onConfirme()
      return
    }
    setArme(true)
    minuterie.current = setTimeout(() => setArme(false), 4000)
  }
  return (
    <button type="button" className={`btn-mini${danger ? ' danger' : ''}${arme ? ' arme' : ''}`} onClick={clic} disabled={disabled} title={titre}>
      {arme ? confirmation : libelle}
    </button>
  )
}

export default function Utilisateurs() {
  const { notifier } = useOutletContext()
  const { utilisateur: moi } = useAuth()
  const [saisie, setSaisie] = useState('')
  const [filtres, setFiltres] = useState({ recherche: '', role: '', actif: '' })
  const [version, setVersion] = useState(0)
  const [enCours, setEnCours] = useState(null)
  const { donnees, erreur } = useUtilisateurs(filtres, version)

  // Recherche lancée 300 ms après la dernière frappe.
  useEffect(() => {
    const t = setTimeout(() => setFiltres((f) => (f.recherche === saisie.trim() ? f : { ...f, recherche: saisie.trim() })), 300)
    return () => clearTimeout(t)
  }, [saisie])

  async function modifier(u, changements, message) {
    setEnCours(u.id)
    try {
      await modifierUtilisateur(u.id, changements)
      notifier(message)
      setVersion((v) => v + 1)
    } catch (e) {
      const er = erreursDeChamps(e)
      notifier(er.role || er.is_active || er.general || 'Modification impossible.')
    } finally {
      setEnCours(null)
    }
  }

  const comptes = donnees ?? []
  const actifs = comptes.filter((u) => u.is_active).length
  const filtre = Boolean(filtres.recherche || filtres.role || filtres.actif)

  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">
            {donnees == null ? ' ' : `${pluriel(comptes.length, 'compte')}${filtre ? ' trouvés' : ''} · ${pluriel(actifs, 'actif')}`}
          </div>
          <h1>Utilisateurs</h1>
        </div>
      </div>

      <div className="filtres">
        <label className="saisie recherche">
          <Icone nom="recherche" taille={18} />
          <input value={saisie} onChange={(e) => setSaisie(e.target.value)} placeholder="Rechercher un nom, un e-mail…" aria-label="Rechercher" />
        </label>
        <select className="saisie" value={filtres.role} onChange={(e) => setFiltres((f) => ({ ...f, role: e.target.value }))} aria-label="Rôle">
          <option value="">Tous les rôles</option>
          <option value="agriculteur">Agriculteurs</option>
          <option value="admin">Administrateurs</option>
        </select>
        <select className="saisie" value={filtres.actif} onChange={(e) => setFiltres((f) => ({ ...f, actif: e.target.value }))} aria-label="État du compte">
          <option value="">Tous les états</option>
          <option value="true">Actifs</option>
          <option value="false">Désactivés</option>
        </select>
      </div>

      {erreur && <p className="bandeau-err">Serveur injoignable : la liste des comptes n'a pas pu être chargée.</p>}

      <div className="carte-ap tableau-zone">
        <table className="tableau">
          <thead>
            <tr>
              <th>Utilisateur</th>
              <th>Rôle</th>
              <th>Activité</th>
              <th className="num">Exploitations</th>
              <th>État</th>
              <th className="actions"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {donnees == null && !erreur && <tr><td colSpan={6} className="vide-cellule">Chargement…</td></tr>}
            {donnees != null && !comptes.length && <tr><td colSpan={6} className="vide-cellule">Aucun compte ne correspond à ces critères.</td></tr>}
            {comptes.map((u) => {
              const estMoi = u.id === moi.id
              const admin = u.role === 'admin'
              return (
                <tr key={u.id} className={u.is_active ? '' : 'inactif'}>
                  <td data-label="Utilisateur">
                    <span className="cell-user">
                      <span className={`avatar petit${admin ? ' admin' : ''}`}>{initiales(u)}</span>
                      <span className="coupe">
                        <b>{nomComplet(u)}{estMoi && <em> · vous</em>}</b>
                        <small>{u.email || u.username}</small>
                      </span>
                    </span>
                  </td>
                  <td data-label="Rôle"><span className={`role${admin ? ' admin' : ''}`}>{u.role_libelle}</span></td>
                  <td data-label="Activité">
                    <span className="activite">
                      Inscrit le {dateCourte(u.date_joined)}
                      <small>{u.last_login ? `Connecté ${depuis(u.last_login)}` : 'Jamais connecté'}</small>
                    </span>
                  </td>
                  <td data-label="Exploitations" className="num">
                    {admin ? '—' : <span>{u.nombre_exploitations}<small> · {fmtHa(u.surface_ha)} ha</small></span>}
                  </td>
                  <td data-label="État"><span className={`statut${u.is_active ? '' : ' off'}`}>{u.is_active ? 'Actif' : 'Désactivé'}</span></td>
                  <td className="actions">
                    {estMoi ? (
                      <span className="aide">Votre compte</span>
                    ) : (
                      <span className="boutons">
                        <BoutonConfirme
                          libelle={admin ? 'Retirer admin' : 'Passer admin'}
                          confirmation="Confirmer ?"
                          disabled={enCours === u.id}
                          titre={admin ? 'Repasser ce compte en agriculteur' : 'Donner le rôle administrateur'}
                          onConfirme={() => modifier(u, { role: admin ? 'agriculteur' : 'admin' },
                            admin ? `« ${nomComplet(u)} » est de nouveau agriculteur` : `« ${nomComplet(u)} » est maintenant administrateur`)}
                        />
                        <BoutonConfirme
                          libelle={u.is_active ? 'Désactiver' : 'Réactiver'}
                          confirmation="Confirmer ?"
                          danger={u.is_active}
                          disabled={enCours === u.id}
                          titre={u.is_active ? 'Bloquer la connexion (les données sont conservées)' : 'Autoriser de nouveau la connexion'}
                          onConfirme={() => modifier(u, { is_active: !u.is_active },
                            u.is_active ? `Compte « ${nomComplet(u)} » désactivé` : `Compte « ${nomComplet(u)} » réactivé`)}
                        />
                      </span>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="sec-note nu">
        Un compte désactivé ne peut plus se connecter et sa session en cours est coupée ; ses exploitations sont conservées.
        Aucun compte n'est supprimé depuis cette page.
      </p>
    </div>
  )
}
