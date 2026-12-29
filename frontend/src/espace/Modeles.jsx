import { useState } from 'react'
import { useMetriques } from './donnees.js'
import DeployerModele from './DeployerModele.jsx'
import { actualiserCatalogue } from '../carte/donnees.js'
import './modeles.css'
import { fmt, pluriel } from './format.js'
import { Icone } from './icones.jsx'
import { NIVEAUX, campagneDuJour, libellePrevision, previsionAncienne } from './predictions.js'
import { Indicateur } from './TableauDeBord.jsx'

export default function Modeles() {
  const [version, actualiser] = useState(0)
  const [ouvert, ouvrir] = useState(false)
  const [succes, confirmer] = useState('')
  const { donnees: d, erreur } = useMetriques(version)
  const metriques = d?.metriques ?? []
  const versions = new Set(metriques.map((m) => m.version_modele)).size
  const battent = metriques.filter((m) => m.bat_reference).length
  const compares = metriques.filter((m) => m.bat_reference != null).length
  const zones = metriques.reduce((total, m) => total + m.nombre_predictions, 0)
  function publie(cultures) {
    confirmer(cultures.map((c) => c.nom + ' · ' + pluriel(c.zones, 'gouvernorat')).join(' / '))
    ouvrir(false)
    actualiser((v) => v + 1)
    actualiserCatalogue()
  }

  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">Administration · {libellePrevision(d?.campagne)}</div>
          <h1>Modèles et prédictions</h1>
        </div>
        {!ouvert && <button type="button" className="btn-or grand" disabled={!d?.campagne} onClick={() => { confirmer(''); ouvrir(true) }}>
          <Icone nom="plus" taille={18} />Déployer un modèle
        </button>}
      </div>

      {ouvert && <DeployerModele onFermer={() => ouvrir(false)} onPublie={publie} />}
      {succes && <div className="ml-succes" role="status"><Icone nom="coche" taille={20} /><span><b>Publication réussie</b> · {succes}<br />La culture est disponible dans la carte et les prédictions des agriculteurs.</span></div>}
      {erreur && <p className="bandeau-err">Serveur injoignable : les scores des modèles n'ont pas pu être chargés.</p>}
      {previsionAncienne(d?.campagne) && (
        <p className="bandeau-info">
          La campagne en cours est {campagneDuJour()} : les prévisions importées ({d.campagne}) sont les dernières disponibles.
        </p>
      )}

      <div className="kpis">
        <Indicateur icone="courbe" titre="Modèles déployés" valeur={d ? versions : '—'} sous={d ? `${pluriel(metriques.length, 'culture')} et saisons couvertes` : 'Vérification en cours…'} />
        <Indicateur
          icone="tableau" titre="Calculs vérifiés" valeur={d ? zones : '—'}
          sous="Couples culture et gouvernorat"
        />
        <Indicateur
          icone="coche" titre="Meilleurs que la référence" valeur={compares ? `${battent} / ${compares}` : '—'}
          sous="Selon l’erreur moyenne absolue"
        />
        <Indicateur icone="calendrier" titre="Campagne du modèle" valeur={d?.campagne ?? '—'} sous="Dernières données chargées" />
      </div>

      <div className="carte-ap tableau-zone">
        <div className="ml-entete"><h2>Cultures déployées</h2>
          <button className="btn-sec" type="button" onClick={() => actualiser((v) => v + 1)}>Actualiser</button>
        </div>
        <table className="tableau">
          <thead>
            <tr>
              <th>Culture</th>
              <th>Version</th>
              <th className="num">MAE</th>
              <th className="num">Référence</th>
              <th className="num">RMSE</th>
              <th className="num">R²</th>
              <th className="num">σ</th>
              <th>Test</th>
              <th className="num">Gouv.</th>
            </tr>
          </thead>
          <tbody>
            {d == null && !erreur && <tr><td colSpan={9} className="vide-cellule">Chargement…</td></tr>}
            {d != null && !metriques.length && <tr><td colSpan={9} className="vide-cellule">Aucun modèle opérationnel pour cette campagne.</td></tr>}
            {metriques.map((m) => (
              <tr key={m.culture}>
                <td data-label="Culture">
                  <span className="coupe"><b>{m.culture_nom}</b><small className="ml-actif">{NIVEAUX[m.niveau]}</small></span>
                </td>
                <td data-label="Version">
                  <code>{m.version_modele}</code>
                  <small className="ml-date">{m.prevision_publiee ? 'Prévision régionale du CSV' : 'Calcul à la demande'}</small>
                  {m.publication && <small className="ml-date">Publié le {new Date(m.publication).toLocaleDateString('fr-FR')}</small>}
                </td>
                <td data-label="MAE" className="num">{fmt(m.mae, 3)}</td>
                <td data-label="Référence" className="num">
                  {m.mae_reference == null ? '—' : (
                    <span className={`statut${m.bat_reference ? '' : ' off'}`} title="MAE de la moyenne historique du gouvernorat">
                      {fmt(m.mae_reference, 3)} {m.bat_reference ? '· battue' : '· non battue'}
                    </span>
                  )}
                </td>
                <td data-label="RMSE" className="num">{fmt(m.rmse, 3)}</td>
                <td data-label="R²" className="num">{fmt(m.r2, 3)}</td>
                <td data-label="σ" className="num">{fmt(m.sigma, 3)}</td>
                <td data-label="Test">{m.annees_test || '—'}</td>
                <td data-label="Gouv." className="num">{m.nombre_predictions}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {metriques.some((m) => m.version_modele === 'dattes_v1') && (
        <p className="bandeau-info">Dattes · les erreurs portent sur un indice régional. Le R² de −0,016 sur 2016–2025 indique une faible fiabilité. La carte affiche uniquement l’écart relatif publié.</p>
      )}
      {metriques.some((m) => m.culture === 'olive_huile' && m.version_modele === 'olive_huile_ayoub_v2') && (
        <p className="bandeau-info">Olivier à huile · Test réalisé sur la seule année 2025. Le R² de 0,055 indique que le modèle explique peu les écarts de rendement. La prévision reste indicative.</p>
      )}
      <section className="carte-ap sec-vide avec-icone grand modeles">
        <span className="vignette"><Icone nom="info" taille={22} epaisseur={1.4} /></span>
        <p className="flex">
          <b>Comment lire ce tableau</b>
          « Gouv. » indique le nombre de gouvernorats où le calcul a réussi. Les erreurs et σ sont en t/ha,
          sauf pour l’indice des dattes. Un tiret indique une donnée absente.
        </p>
      </section>
    </div>
  )
}
