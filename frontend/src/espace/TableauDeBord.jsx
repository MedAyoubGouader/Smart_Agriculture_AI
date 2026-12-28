import { Link, useOutletContext } from 'react-router-dom'
import { useAuth } from '../auth/useAuth.js'
import CarteMeteo from './CarteMeteo.jsx'
import { useExploitations, useTableauDeBord } from './donnees.js'
import { LigneTache } from './Planning.jsx'
import { periode, usePlanning } from './planning.js'
import { depuis, fmt, fmtHa, pluriel, semaineEnCours } from './format.js'
import { Icone } from './icones.jsx'
import { traceCulture } from './traces.js'
import MiniCarte from './MiniCarte.jsx'
import { SEUIL_RISQUE, campagneDuJour, libellePrevision, predictionExploitation, useCampagne } from './predictions.js'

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
  const { utilisateur } = useAuth()
  const resume = useTableauDeBord(version)
  const liste = useExploitations(version)
  const CAMPAGNE = useCampagne()

  const exploitations = (liste.donnees ?? []).map((e) => {
    const prediction = predictionExploitation(e)
    return { ...e, prediction }
  })
  const alertes = exploitations
    .filter((e) => !e.prediction.na && e.prediction.risque != null && e.prediction.risque > SEUIL_RISQUE)
    .sort((a, b) => b.prediction.risque - a.prediction.risque)
  const r = resume.donnees
  const couleurs = {}
  // Couleur d'un gouvernorat sur la mini-carte = classe de sa première exploitation (comme la maquette).
  exploitations.forEach((e) => {
    couleurs[e.gouvernorat] ??= e.prediction.classe.point
  })
  const chargement = !r || !liste.donnees

  // Planning : tâches non faites des 7 prochains jours (et en retard), pour les exploitations existantes.
  const planning = usePlanning(utilisateur.id, version)
  const parId = new Map(exploitations.map((e) => [e.id, e]))
  const ouvertes = liste.donnees && planning.taches
    ? planning.taches.filter((t) => parId.has(t.exploitation) && ['retard', 'semaine'].includes(periode(t))).sort((a, b) => a.date.localeCompare(b.date))
    : null
  const semaine = ouvertes ?? []
  const enRetard = semaine.filter((t) => periode(t) === 'retard').length
  const aVenir = ouvertes && ouvertes.filter((t) => periode(t) === 'semaine')

  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">Campagne {campagneDuJour()} · {semaineEnCours()}</div>
          <h1>Bonjour {prenom}</h1>
        </div>
        <Link to="/" className="btn-sec"><Icone nom="carte" taille={18} />Ouvrir la carte</Link>
        <button type="button" className="btn-or" onClick={() => ouvrirPanneau()}><Icone nom="plus" taille={18} epaisseur={1.8} />Ajouter une exploitation</button>
      </div>

      {(resume.erreur || liste.erreur) && <p className="bandeau-err">Serveur injoignable : les données n'ont pas pu être chargées.</p>}

      <div className="kpis trois">
        <Indicateur
          icone="ferme" titre="Exploitations" valeur={r ? r.nombre_exploitations : '—'}
          sous={r ? (r.gouvernorats.length ? `dans ${pluriel(r.gouvernorats.length, 'gouvernorat')}` : 'aucune pour le moment') : ' '}
        />
        <Indicateur
          icone="surface" titre="Surface totale" valeur={r ? fmtHa(r.surface_totale_ha) : '—'} unite="ha"
          sous={r ? `dont ${fmtHa(r.surface_cereales_ha)} ha en céréales` : ' '}
        />
        <Indicateur
          icone="calendrier" titre="Tâches à venir" valeur={aVenir ? aVenir.length : '—'}
          sous={aVenir ? (enRetard ? `dans les 7 jours · ${enRetard} en retard` : 'dans les 7 prochains jours') : ' '}
        />
      </div>

      {/* Météo des gouvernorats de mes exploitations (attend le résumé pour ne pas charger Tunis pour rien). */}
      {r && <CarteMeteo gouvernorats={r.gouvernorats} />}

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
              <p>Aucune exploitation pour le moment. Ajoutez-en une pour obtenir la prédiction de rendement de la campagne {libellePrevision(CAMPAGNE)}.</p>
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
                <small>{e.prediction.na ? e.prediction.motif ?? 'Pas de prédiction fiable' : `[${fmt(e.prediction.lo)} – ${fmt(e.prediction.hi)}]`}</small>
              </span>
              <span className="col-pastille"><Pastille classe={e.prediction.classe} /></span>
            </div>
          ))}
          {exploitations.length > 0 && (
            <p className="sec-note">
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
          <div className="sec-tete">
            <h2>Tâches de la semaine</h2>
            {semaine.length > 0 && <span className="compteur">{semaine.length}</span>}
            <span className="flex" />
            <Link to="/espace/planning" className="lien-ap">Planning complet</Link>
          </div>
          {planning.taches && !semaine.length && (
            <div className="sec-vide avec-icone">
              <span className="vignette"><Icone nom="calendrier" taille={22} epaisseur={1.4} /></span>
              <p>
                <b>{planning.taches.length ? 'Rien à faire cette semaine' : 'Pas encore de planning'}</b>
                {planning.taches.length
                  ? 'Les prochaines tâches sont dans le planning.'
                  : "L'assistant propose un calendrier pour chaque exploitation (semis, fertilisation, irrigation, traitement, récolte), modifiable et à cocher."}
              </p>
            </div>
          )}
          {semaine.slice(0, 5).map((t) => (
            <LigneTache key={t.id} t={t} ferme={parId.get(t.exploitation)} afficherFerme compacte onBasculer={() => planning.basculer(t).catch(() => {})} />
          ))}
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
