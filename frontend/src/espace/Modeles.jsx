import { useMetriques } from './donnees.js'
import { fmt, pluriel } from './format.js'
import { Icone } from './icones.jsx'
import { NIVEAUX, campagneDuJour, libellePrevision, previsionAncienne } from './predictions.js'
import { Indicateur } from './TableauDeBord.jsx'

const dateHeure = (iso) => new Date(iso).toLocaleString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' })

// Espace administrateur · « Modèles et prédictions » : scores de chaque modèle importé et état du dernier import.
export default function Modeles() {
  const { donnees: d, erreur } = useMetriques()
  const metriques = d?.metriques ?? []
  const battent = metriques.filter((m) => m.bat_reference).length
  const imp = d?.dernier_import

  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">Campagne prévue {libellePrevision(d?.campagne)}</div>
          <h1>Modèles et prédictions</h1>
        </div>
      </div>

      {erreur && <p className="bandeau-err">Serveur injoignable : les scores des modèles n'ont pas pu être chargés.</p>}
      {previsionAncienne(d?.campagne) && (
        <p className="bandeau-info">
          La campagne en cours est {campagneDuJour()} : les prévisions importées ({d.campagne}) sont les dernières disponibles.
          Déposez les fichiers de prévisions {campagneDuJour()} dans data/modelling puis relancez la commande importer_predictions.
        </p>
      )}

      <div className="kpis">
        <Indicateur icone="courbe" titre="Cultures prévues" valeur={d ? metriques.length : '—'} sous={d ? 'un modèle par culture (céréales : modèle commun)' : ' '} />
        <Indicateur
          icone="tableau" titre="Prévisions importées" valeur={imp ? imp.nombre_predictions : '—'}
          sous={imp ? `${pluriel(imp.fichiers.length, 'fichier')} lus` : 'aucun import'}
        />
        <Indicateur
          icone="coche" titre="Battent la référence" valeur={d ? `${battent} / ${metriques.length}` : '—'}
          sous="MAE du modèle < MAE de la moyenne historique"
        />
        <Indicateur icone="calendrier" titre="Dernier import" valeur={imp ? new Date(imp.date).toLocaleDateString('fr-FR') : '—'} sous={imp ? dateHeure(imp.date) : ' '} />
      </div>

      <div className="carte-ap tableau-zone">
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
            {d != null && !metriques.length && <tr><td colSpan={9} className="vide-cellule">Aucun modèle importé : lancez la commande d'import.</td></tr>}
            {metriques.map((m) => (
              <tr key={m.culture}>
                <td data-label="Culture">
                  <span className="coupe"><b>{m.culture_nom}</b><small>{NIVEAUX[m.niveau]}</small></span>
                </td>
                <td data-label="Version"><code>{m.version_modele}</code></td>
                <td data-label="MAE" className="num">{fmt(m.mae, 3)}</td>
                <td data-label="Référence" className="num">
                  {m.mae_reference == null ? '—' : (
                    <span className={`statut${m.bat_reference ? '' : ' off'}`} title="MAE de la moyenne historique du gouvernorat">
                      {fmt(m.mae_reference, 3)} {m.bat_reference ? '· battue' : '· non battue'}
                    </span>
                  )}
                </td>
                <td data-label="RMSE" className="num">{fmt(m.rmse, 3)}</td>
                <td data-label="R²" className="num">{fmt(m.r2, 2)}</td>
                <td data-label="σ" className="num">{fmt(m.sigma, 3)}</td>
                <td data-label="Test">{m.annees_test}</td>
                <td data-label="Gouv." className="num">{m.nombre_predictions}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {imp?.avertissements?.length > 0 && (
        <section className="carte-ap pad">
          <div className="sec-tete nu"><h2>Avertissements du dernier import</h2></div>
          <ul className="liste-aide">{imp.avertissements.map((a) => <li key={a}>{a}</li>)}</ul>
        </section>
      )}

      <section className="carte-ap sec-vide avec-icone grand modeles">
        <span className="vignette"><Icone nom="info" taille={22} epaisseur={1.4} /></span>
        <p className="flex">
          <b>Remplacer un modèle</b>
          Les modèles sont entraînés dans Google Colab. Pour en changer, remplacez ses fichiers
          <code> predictions_&lt;culture&gt;.csv</code> et <code>metriques_&lt;culture&gt;.csv</code> dans <code>data/modelling/</code>,
          puis lancez <code>python manage.py importer_predictions</code> (et <code>importer_historique</code> pour l'historique).
          Aucun code à modifier. MAE, RMSE et σ sont en t/ha ; σ sert à la fourchette à {fmt((d?.seuils?.confiance ?? 0.8) * 100, 0)} %
          et au risque de faible rendement (moins de {fmt((d?.seuils?.faible ?? 0.8) * 100, 0)} % de la moyenne du gouvernorat).
        </p>
      </section>
    </div>
  )
}
