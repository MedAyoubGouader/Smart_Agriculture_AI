import { Link, useOutletContext } from 'react-router-dom'
import { useExploitations, useTableauDeBord } from './donnees.js'
import { depuis, fmt, fmtHa, fmtT, pluriel, semaineEnCours } from './format.js'
import { Icone } from './icones.jsx'
import { traceCulture } from './traces.js'
import MiniCarte from './MiniCarte.jsx'
import { CAMPAGNE, DEMONSTRATION, SEUIL_RISQUE, predictionExploitation } from './predictions.js'

export function Indicateur({ icone, titre, valeur, unite, sous }) {
  return (
    <div className="carte-ap kpi">
      <div className="kpi-titre"><Icone nom={icone} taille={17} />{titre}</div>
      <div className="kpi-val">{valeur}{unite && <small>{unite}</small>}</div>
      <div className="kpi-sous">{sous}</div>
    </div>
  )
}

export function Pastille({ classe }) {
  return (
    <span className="pastille" style={{ background: classe.bg, color: classe.fg }}>
      <span style={{ background: classe.point }} />
      {classe.libelle}
    </span>
  )
}

export default function TableauDeBord() {
  const { ouvrirPanneau, version, prenom } = useOutletContext()
  const resume = useTableauDeBord(version)
  const liste = useExploitations(version)

  const exploitations = (liste.donnees ?? []).map((e) => {
    const prediction = predictionExploitation(e)
    return { ...e, prediction, production: prediction.production }
  })
  const avecPrediction = exploitations.filter((e) => e.production)
  const production = avecPrediction.reduce(
    (t, e) => ({ v: t.v + e.production.v, lo: t.lo + e.production.lo, hi: t.hi + e.production.hi }),
    { v: 0, lo: 0, hi: 0 },
  )
  const alertes = exploitations
    .filter((e) => !e.prediction.na && e.prediction.risque > SEUIL_RISQUE)
    .sort((a, b) => b.prediction.risque - a.prediction.risque)
  const r = resume.donnees
  const couleurs = {}
  // Couleur d'un gouvernorat sur la mini-carte = classe de sa première exploitation (comme la maquette).
  exploitations.forEach((e) => {
    couleurs[e.gouvernorat] ??= e.prediction.classe.point
  })
  const chargement = !r || !liste.donnees

  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">Campagne {CAMPAGNE} · {semaineEnCours()}</div>
          <h1>Bonjour {prenom}</h1>
        </div>
        <Link to="/" className="btn-sec"><Icone nom="carte" taille={18} />Ouvrir la carte</Link>
        <button type="button" className="btn-or" onClick={() => ouvrirPanneau()}><Icone nom="plus" taille={18} epaisseur={1.8} />Ajouter une exploitation</button>
      </div>

      {(resume.erreur || liste.erreur) && <p className="bandeau-err">Serveur injoignable : les données n'ont pas pu être chargées.</p>}

      <div className="kpis">
        <Indicateur
          icone="ferme" titre="Exploitations" valeur={r ? r.nombre_exploitations : '—'}
          sous={r ? (r.gouvernorats.length ? `dans ${pluriel(r.gouvernorats.length, 'gouvernorat')}` : 'aucune pour le moment') : ' '}
        />
        <Indicateur
          icone="surface" titre="Surface totale" valeur={r ? fmtHa(r.surface_totale_ha) : '—'} unite="ha"
          sous={r ? `dont ${fmtHa(r.surface_cereales_ha)} ha en céréales` : ' '}
        />
        <Indicateur
          icone="courbe" titre="Production estimée" valeur={avecPrediction.length ? fmtT(production.v) : '—'} unite={avecPrediction.length ? 't' : ''}
          sous={avecPrediction.length ? `[${fmtT(production.lo)} – ${fmtT(production.hi)}] t · campagne ${CAMPAGNE}` : 'aucune prédiction disponible'}
        />
        <Indicateur icone="calendrier" titre="Tâches à venir" valeur="—" sous="planning bientôt disponible" />
      </div>

      <div className="grille-2">
        <section className="carte-ap">
          <div className="sec-tete">
            <h2>Mes dernières prédictions</h2>
            <span className="flex" />
            <Link to="/espace/exploitations" className="lien-ap">Tout voir</Link>
          </div>
          {chargement && <p className="sec-vide">Chargement…</p>}
          {!chargement && !exploitations.length && (
            <div className="sec-vide">
              <p>Aucune exploitation pour le moment. Ajoutez-en une pour obtenir la prédiction de rendement de la campagne {CAMPAGNE}.</p>
              <button type="button" className="btn-or petit" onClick={() => ouvrirPanneau()}><Icone nom="plus" taille={16} epaisseur={1.8} />Ajouter une exploitation</button>
            </div>
          )}
          {exploitations.slice(0, 5).map((e) => (
            <div key={e.id} className="ligne-pred">
              <span className="vignette"><Icone d={traceCulture(e.culture, e.categorie)} taille={22} epaisseur={1.4} /></span>
              <span className="flex coupe">
                <b>{e.nom}</b>
                <small>{e.culture_nom} · {e.gouvernorat_nom} · {depuis(e.date_modification)}</small>
              </span>
              <span className="val-pred">
                <b>{e.prediction.na ? '—' : `${fmt(e.prediction.v)} t/ha`}</b>
                <small>{e.prediction.na ? 'Pas de prédiction fiable' : `[${fmt(e.prediction.lo)} – ${fmt(e.prediction.hi)}]`}</small>
              </span>
              <span className="col-pastille"><Pastille classe={e.prediction.classe} /></span>
            </div>
          ))}
          {exploitations.length > 0 && (
            <p className="sec-note">
              {DEMONSTRATION && <b>Valeurs de démonstration. </b>}
              Estimation issue d'un modèle statistique, non une garantie.
            </p>
          )}
        </section>

        <section className="carte-ap">
          <div className="sec-tete">
            <h2>Alertes</h2>
            {alertes.length > 0 && <span className="compteur">{alertes.length}</span>}
          </div>
          {!chargement && !alertes.length && <p className="sec-vide">Aucune alerte pour le moment.</p>}
          {alertes.slice(0, 4).map((e) => (
            <div key={e.id} className="ligne-alerte">
              <span className="vignette petite ambre"><Icone nom="alerte" taille={18} /></span>
              <span>
                <b>Risque de faible rendement : {e.prediction.risque} %</b>
                {e.nom}, {e.gouvernorat_nom} · {e.culture_nom.toLowerCase()}. Seuil de vigilance dépassé ({SEUIL_RISQUE} %).
              </span>
            </div>
          ))}
        </section>
      </div>

      <div className="grille-2">
        <section className="carte-ap">
          <div className="sec-tete"><h2>Tâches de la semaine</h2></div>
          <div className="sec-vide avec-icone">
            <span className="vignette"><Icone nom="calendrier" taille={22} epaisseur={1.4} /></span>
            <p>
              <b>Planning bientôt disponible</b>
              Un calendrier cultural sera proposé pour chaque exploitation (semis, fertilisation, irrigation, traitement,
              récolte), modifiable et à cocher.
            </p>
          </div>
        </section>

        <section className="carte-ap pad">
          <div className="sec-tete nu">
            <h2>Mes gouvernorats</h2>
            <span className="flex" />
            <Link to="/" className="lien-ap">Carte complète</Link>
          </div>
          <div className="gouvs">
            <MiniCarte couleurs={couleurs} />
            <div className="gouvs-liste">
              {r && !r.gouvernorats.length && <p className="sec-vide nu">Vos gouvernorats apparaîtront ici.</p>}
              {r?.gouvernorats.map((g) => {
                const siennes = exploitations.filter((e) => e.gouvernorat === g.pcode)
                return (
                  <div key={g.pcode} className="gouv">
                    <span className="carre" style={{ background: couleurs[g.pcode] }} />
                    <span className="flex">
                      <b>{g.nom}</b>
                      <small>
                        {siennes.map((e) => `${e.culture_nom} ${e.prediction.na ? '—' : fmt(e.prediction.v) + ' t/ha'}`).join(' · ')}
                      </small>
                    </span>
                    <span className="ar" lang="ar">{g.nom_ar}</span>
                  </div>
                )
              })}
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}
