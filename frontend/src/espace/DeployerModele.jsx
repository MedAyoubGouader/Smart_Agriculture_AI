import { useState } from 'react'
import { deployer, useOptionsDeploiement } from './donnees.js'
import { Icone } from './icones.jsx'

const codePour = (nom) => nom.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  .replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40)

function Exemple({ nom, contenu, enfants }) {
  return <a download={nom} href={'data:text/csv;charset=utf-8,' + encodeURIComponent(contenu)}>{enfants}</a>
}

export default function DeployerModele({ onFermer, onPublie }) {
  const { donnees: options, erreur } = useOptionsDeploiement()
  const [profil, choisir] = useState('tableau')
  const [nom, nommer] = useState('')
  const [code, coder] = useState('')
  const [envoi, envoyer] = useState(false)
  const [message, signaler] = useState('')
  const groupe = profil === 'cereales'
  const cle = groupe ? 'cereales' : code
  const exemple = 'pcode,moyenne_historique,pluie_mm,temperature_c\n' +
    (options?.gouvernorats ?? []).map((g) => g.pcode + ',,,').join('\n')

  async function soumettre(e) {
    e.preventDefault()
    const corps = new FormData(e.currentTarget)
    corps.set('campagne', options.campagne)
    if (!corps.get('scores')?.size) corps.delete('scores')
    if (corps.get('modele').size > 32 * 1024 ** 2) {
      signaler('Le fichier du modèle dépasse 32 Mo.')
      return
    }
    signaler('')
    envoyer(true)
    try {
      const { data } = await deployer(corps)
      onPublie(data.cultures)
    } catch (echec) {
      const data = echec.response?.data
      signaler(data && typeof data === 'object' ? Object.values(data).flat().join(' ') : 'Publication impossible. Vérifiez la connexion au serveur.')
    } finally {
      envoyer(false)
    }
  }

  return (
    <section className="carte-ap ml-panel" aria-labelledby="titre-deploiement">
      <div className="ml-entete">
        <h2 id="titre-deploiement">Déployer un nouveau modèle</h2>
        <button type="button" className="btn-sec" onClick={onFermer} disabled={envoi}>Annuler</button>
      </div>
      {erreur && <p role="alert" className="bandeau-err">Chargement impossible. Fermez le formulaire et réessayez.</p>}
      {!options && !erreur && <p role="status">Chargement des paramètres…</p>}
      {options && <form onSubmit={soumettre}>
        <fieldset disabled={envoi}>
          <div className="ml-grille">
            <div>
              <div className="ml-etape"><span>1</span>Culture et version</div>
              <label>Format du modèle
                <select name="profil" value={profil} onChange={(e) => { choisir(e.target.value); signaler('') }}>
                  <option value="tableau">Régression par gouvernorat</option>
                  {options.cereales && <option value="cereales">Modèle commun à climat mensuel · cereales_v1</option>}
                </select>
              </label>
              {!groupe ? <>
                <label>Nom de la culture
                  <input name="nom" required maxLength={100} value={nom} placeholder="Nom affiché sur le site"
                    onChange={(e) => { nommer(e.target.value); coder(codePour(e.target.value)) }} />
                </label>
                <div className="ml-duo">
                  <label>Code culture<input required name="code" value={code} maxLength={40} pattern="[a-z0-9_]+" onChange={(e) => coder(e.target.value)} /></label>
                  <label>Version<input required name="version" placeholder="v1" maxLength={60} pattern="[a-zA-Z0-9_.\-]+" /></label>
                </div>
                <label>Catégorie<select name="categorie" required defaultValue="">
                  <option value="" disabled>Choisir une catégorie</option>
                  {options.categories.map((c) => <option key={c.code} value={c.code}>{c.nom}</option>)}
                </select></label>
              </> : <p>Le serveur réutilisera les variables climatiques et vérifiera les résultats du modèle commun avec les prévisions de référence.</p>}
              <p className="ml-aide">Campagne de la carte · <b>{options.campagne}</b><br />Unité attendue · tonnes par hectare</p>
            </div>
            <div>
              <div className="ml-etape"><span>2</span>Fichiers à vérifier</div>
              <div className="ml-confiance">Sur le PC du serveur, placez le fichier de confiance à cet emplacement, puis sélectionnez-le ci-dessous.
                <code>data/modelling/a_publier/{cle || 'code_culture'}.joblib</code>
              </div>
              <label>Modèle entraîné · 32 Mo maximum<input type="file" name="modele" accept=".joblib" required /></label>
              {!groupe && <>
                <label>Valeurs régionales · CSV<input type="file" name="zones" accept=".csv" required /></label>
                <details>
                  <summary>Préparer le CSV régional</summary>
                  Une ligne par gouvernorat couvert. Gardez pcode et moyenne_historique (t/ha), puis ajoutez les colonnes numériques du modèle avec leurs valeurs par défaut. Retirez les lignes inutilisées.
                  <p>Les variables culture, gouvernorat, pcode et annee sont fournies automatiquement si le modèle les attend.</p>
                  <Exemple nom="zones.csv" contenu={exemple} enfants="Télécharger le gabarit des gouvernorats" />
                </details>
                <label>Résultats du test · CSV facultatif<input type="file" name="scores" accept=".csv" /></label>
                <Exemple nom="scores.csv" contenu={'mae,rmse,r2,mae_reference,ecart_type_erreur,annees_test\n'} enfants="Télécharger le gabarit des scores" />
                <label className="ml-confirmer">
                  <input type="checkbox" name="remplacer" />
                  Remplacer les prévisions existantes de cette campagne après sauvegarde, si la culture est inactive.
                </label>
              </>}
            </div>
          </div>
          {message && <p role="alert" className="bandeau-err">{message}</p>}
          <div className="ml-pied">
            <span>Publication après vérification de chaque gouvernorat.</span>
            <button className="btn-or grand" type="submit" disabled={envoi || !options.campagne}>
              {envoi ? <span className="rouet" /> : <Icone nom="coche" taille={17} />}
              {envoi ? 'Vérification en cours…' : 'Vérifier et déployer'}
            </button>
          </div>
        </fieldset>
      </form>}
    </section>
  )
}
