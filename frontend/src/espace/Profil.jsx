import { useState } from 'react'
import { Link, useNavigate, useOutletContext } from 'react-router-dom'
import api, { erreursDeChamps, jetons } from '../api/client.js'
import { useAuth } from '../auth/useAuth.js'
import { useVerificationMotDePasse } from '../auth/useVerificationMotDePasse.js'
import { Icone } from './icones.jsx'

const moisAnnee = (iso) => new Date(iso).toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' })

function Informations({ utilisateur, onEnregistre }) {
  const initial = { first_name: utilisateur.first_name, last_name: utilisateur.last_name, email: utilisateur.email }
  const [form, setForm] = useState(initial)
  const [erreurs, setErreurs] = useState({})
  const [envoi, setEnvoi] = useState(false)
  const modifie = Object.keys(initial).some((k) => form[k].trim() !== (utilisateur[k] ?? ''))

  const changer = (champ) => (e) => {
    setForm((f) => ({ ...f, [champ]: e.target.value }))
    setErreurs((er) => ({ ...er, [champ]: '', general: '' }))
  }

  async function enregistrer(e) {
    e.preventDefault()
    const donnees = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim()]))
    const er = {}
    if (!donnees.first_name) er.first_name = 'Champ obligatoire.'
    if (!donnees.last_name) er.last_name = 'Champ obligatoire.'
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(donnees.email)) er.email = 'Adresse e-mail invalide.'
    if (Object.keys(er).length) return setErreurs(er)
    setEnvoi(true)
    try {
      const { data } = await api.patch('/comptes/profil/', donnees)
      setForm({ first_name: data.first_name, last_name: data.last_name, email: data.email })
      onEnregistre(data)
    } catch (erreur) {
      setErreurs(erreursDeChamps(erreur))
    } finally {
      setEnvoi(false)
    }
  }

  const bord = (champ) => (erreurs[champ] ? ' err' : '')
  return (
    <form className="carte-ap pad formulaire" onSubmit={enregistrer} noValidate>
      <div className="sec-tete nu"><h2>Informations personnelles</h2></div>
      {erreurs.general && <p className="bandeau-err">{erreurs.general}</p>}
      <div className="deux-col">
        <label className="champ">
          <span>Prénom</span>
          <input className={'saisie' + bord('first_name')} value={form.first_name} onChange={changer('first_name')} autoComplete="given-name" maxLength={150} />
          {erreurs.first_name && <span className="msg-err">{erreurs.first_name}</span>}
        </label>
        <label className="champ">
          <span>Nom</span>
          <input className={'saisie' + bord('last_name')} value={form.last_name} onChange={changer('last_name')} autoComplete="family-name" maxLength={150} />
          {erreurs.last_name && <span className="msg-err">{erreurs.last_name}</span>}
        </label>
      </div>
      <label className="champ">
        <span>Adresse e-mail</span>
        <input className={'saisie' + bord('email')} type="email" value={form.email} onChange={changer('email')} autoComplete="email" />
        {erreurs.email && <span className="msg-err">{erreurs.email}</span>}
      </label>
      <label className="champ">
        <span>Nom d'utilisateur <em>· non modifiable</em></span>
        <input className="saisie" value={utilisateur.username} disabled />
      </label>
      <div className="form-pied">
        {modifie && <button type="button" className="btn-sec" onClick={() => { setForm(initial); setErreurs({}) }}>Annuler</button>}
        <button type="submit" className="btn-or" disabled={!modifie || envoi}>
          {envoi && <span className="rouet" />}
          {envoi ? 'Enregistrement…' : 'Enregistrer'}
        </button>
      </div>
    </form>
  )
}

function MotDePasse({ utilisateur, onModifie }) {
  const vide = { ancien: '', nouveau: '', confirmation: '' }
  const [form, setForm] = useState(vide)
  const [visible, setVisible] = useState(false)
  const [erreurs, setErreurs] = useState({})
  const [envoi, setEnvoi] = useState(false)
  // Mêmes règles qu'à l'inscription, vérifiées en direct par le serveur.
  const verification = useVerificationMotDePasse({
    username: utilisateur.username, first_name: utilisateur.first_name, last_name: utilisateur.last_name,
    email: utilisateur.email, password1: form.nouveau,
  })
  const identiques = form.nouveau !== '' && form.nouveau === form.confirmation
  const peutEnvoyer = form.ancien && verification.valide && identiques && !envoi

  const changer = (champ) => (e) => {
    setForm((f) => ({ ...f, [champ]: e.target.value }))
    setErreurs({})
  }

  async function enregistrer(e) {
    e.preventDefault()
    if (!peutEnvoyer) return
    setEnvoi(true)
    try {
      const { data } = await api.put('/comptes/profil/mot-de-passe/', {
        ancien_mot_de_passe: form.ancien, nouveau_mot_de_passe1: form.nouveau, nouveau_mot_de_passe2: form.confirmation,
      })
      jetons.enregistrer(data) // nouveaux jetons : cette session reste ouverte, les autres sont déconnectées
      setForm(vide)
      onModifie()
    } catch (erreur) {
      const er = erreursDeChamps(erreur)
      setErreurs({ ancien: er.ancien_mot_de_passe, nouveau: er.nouveau_mot_de_passe1 || er.nouveau_mot_de_passe2, general: er.general })
    } finally {
      setEnvoi(false)
    }
  }

  const type = visible ? 'text' : 'password'
  return (
    <form className="carte-ap pad formulaire" onSubmit={enregistrer} noValidate>
      <div className="sec-tete nu">
        <h2>Mot de passe</h2>
        <span className="flex" />
        <button type="button" className="lien-ap" onClick={() => setVisible((v) => !v)}>{visible ? 'Masquer' : 'Afficher'}</button>
      </div>
      {erreurs.general && <p className="bandeau-err">{erreurs.general}</p>}
      <label className="champ">
        <span>Mot de passe actuel</span>
        <input className={'saisie' + (erreurs.ancien ? ' err' : '')} type={type} value={form.ancien} onChange={changer('ancien')} autoComplete="current-password" />
        {erreurs.ancien && <span className="msg-err">{erreurs.ancien}</span>}
      </label>
      <label className="champ">
        <span>Nouveau mot de passe</span>
        <input className={'saisie' + (erreurs.nouveau ? ' err' : '')} type={type} value={form.nouveau} onChange={changer('nouveau')} autoComplete="new-password" aria-describedby="criteres-mdp" />
        {erreurs.nouveau && <span className="msg-err">{erreurs.nouveau}</span>}
      </label>
      {form.nouveau && (
        <ul className="criteres-ap" id="criteres-mdp" aria-live="polite">
          {verification.criteres.map((c) => (
            <li key={c.texte} className={verification.etat === 'en-cours' ? '' : c.valide ? 'ok' : 'ko'}>
              <Icone nom={c.valide ? 'coche' : 'croix'} taille={14} epaisseur={2} />
              {c.texte}
            </li>
          ))}
        </ul>
      )}
      <label className="champ">
        <span>Confirmation</span>
        <input className={'saisie' + (form.confirmation && !identiques ? ' err' : '')} type={type} value={form.confirmation} onChange={changer('confirmation')} autoComplete="new-password" />
        {form.confirmation && !identiques && <span className="msg-err">Les deux mots de passe ne correspondent pas.</span>}
      </label>
      <div className="form-pied">
        <span className="aide flex">Vos autres sessions (autres appareils) seront déconnectées.</span>
        <button type="submit" className="btn-or" disabled={!peutEnvoyer}>
          {envoi && <span className="rouet" />}
          {envoi ? 'Modification…' : 'Changer le mot de passe'}
        </button>
      </div>
    </form>
  )
}

export default function Profil() {
  const { notifier } = useOutletContext()
  const { utilisateur, setUtilisateur, deconnexion } = useAuth()
  const navigate = useNavigate()
  const admin = utilisateur.role === 'admin'
  const nom = [utilisateur.first_name, utilisateur.last_name].filter(Boolean).join(' ') || utilisateur.username
  const initiales = ((utilisateur.first_name?.[0] ?? utilisateur.username[0]) + (utilisateur.last_name?.[0] ?? '')).toUpperCase()

  async function seDeconnecter() {
    await deconnexion()
    navigate('/', { replace: true })
  }

  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">{utilisateur.role_libelle} · membre depuis {moisAnnee(utilisateur.date_joined)}</div>
          <h1>Profil</h1>
        </div>
      </div>

      <div className="grille-2 profil">
        <div className="pile">
          <Informations
            key={utilisateur.id}
            utilisateur={utilisateur}
            onEnregistre={(data) => { setUtilisateur(data); notifier('Profil mis à jour') }}
          />
          <MotDePasse utilisateur={utilisateur} onModifie={() => notifier('Mot de passe modifié · autres sessions déconnectées')} />
        </div>

        <div className="pile">
          <section className="carte-ap pad resume-compte">
            <span className={`avatar grand${admin ? ' admin' : ''}`}>{initiales}</span>
            <b className="resume-nom">{nom}</b>
            <span className="resume-mail">{utilisateur.email}</span>
            <span className={`role${admin ? ' admin' : ''}`}>{utilisateur.role_libelle}</span>
            <dl>
              <div><dt>Nom d'utilisateur</dt><dd>{utilisateur.username}</dd></div>
              <div><dt>Membre depuis</dt><dd>{new Date(utilisateur.date_joined).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })}</dd></div>
            </dl>
            {admin ? (
              <p className="aide">
                Votre compte gère la plateforme. Le rôle se modifie depuis la page <Link to="/espace/utilisateurs" className="lien-ap">Utilisateurs</Link>,
                par un autre administrateur.
              </p>
            ) : (
              <p className="aide">
                Vos exploitations et leurs prédictions sont dans <Link to="/espace/exploitations" className="lien-ap">Mes exploitations</Link>.
              </p>
            )}
          </section>
          <section className="carte-ap pad">
            <div className="sec-tete nu"><h2>Session</h2></div>
            <p className="aide">Vous êtes connecté sur cet appareil. La session reste ouverte 7 jours sans activité.</p>
            <button type="button" className="btn-sec" onClick={seDeconnecter}><Icone nom="sortie" taille={18} />Se déconnecter</button>
          </section>
        </div>
      </div>
    </div>
  )
}
