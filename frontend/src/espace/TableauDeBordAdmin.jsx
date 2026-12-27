import { useState } from 'react'
import { Link, useOutletContext } from 'react-router-dom'
import CarteMeteo from './CarteMeteo.jsx'
import { useMetriques, useTableauDeBordAdmin } from './donnees.js'
import { depuis, fmt, fmtHa, pluriel } from './format.js'
import { Icone } from './icones.jsx'
import MiniCarte from './MiniCarte.jsx'
import { Indicateur } from './TableauDeBord.jsx'
import { traceCulture } from './traces.js'

// Dégradé séquentiel à une seule teinte (olive) pour la surface déclarée : ce ne sont pas des prédictions,
// donc jamais de vert / ambre / rouge.
const CLAIR = [233, 236, 221]
const FONCE = [60, 74, 26]
const degrade = (t) => 'rgb(' + CLAIR.map((c, i) => Math.round(c + (FONCE[i] - c) * t)).join(',') + ')'
const VIDE = '#ECE9E1'

const nomMois = (cle, format = 'short') =>
  new Date(cle + '-01T12:00:00').toLocaleDateString('fr-FR', { month: format, ...(format === 'long' ? { year: 'numeric' } : {}) })

function GraphiqueInscriptions({ mois }) {
  const max = Math.max(1, ...mois.map((m) => m.nombre))
  const total = mois.reduce((t, m) => t + m.nombre, 0)
  const iMax = mois.findIndex((m) => m.nombre === max)
  return (
    <>
      <div className="barres" role="img" aria-label={`Inscriptions d'agriculteurs sur 12 mois : ${total} au total`}>
        {mois.map((m, i) => {
          // Étiquette sélective : le mois le plus haut et le mois en cours seulement.
          const etiquette = m.nombre > 0 && (i === iMax || i === mois.length - 1)
          return (
            <div key={m.mois} className="barre-col" tabIndex={0}>
              <span className="barre-info" role="tooltip">
                {nomMois(m.mois, 'long')} : {pluriel(m.nombre, 'inscription')}
              </span>
              <span className="barre-zone">
                {etiquette && <span className="barre-val" style={{ bottom: `calc(${(m.nombre / max) * 100}% + 4px)` }}>{m.nombre}</span>}
                <span className="barre" style={{ height: m.nombre ? `${Math.max(3, (m.nombre / max) * 100)}%` : 0 }} />
              </span>
              <span className="barre-mois">{nomMois(m.mois)}</span>
            </div>
          )
        })}
      </div>
      <table className="sr-only">
        <caption>Inscriptions d'agriculteurs par mois</caption>
        <tbody>
          {mois.map((m) => <tr key={m.mois}><th>{nomMois(m.mois, 'long')}</th><td>{m.nombre}</td></tr>)}
        </tbody>
      </table>
    </>
  )
}

function BarresCultures({ cultures }) {
  const max = Math.max(1, ...cultures.map((c) => c.nombre))
  return (
    <div className="hbarres">
      {cultures.map((c) => (
        <div key={c.code} className="hbarre" title={`${c.nom} : ${pluriel(c.nombre, 'exploitation')}, ${fmtHa(c.surface_ha)} ha`}>
          <span className="hbarre-nom">
            <Icone d={traceCulture(c.code, c.categorie)} taille={16} epaisseur={1.4} />
            {c.nom}
          </span>
          <span className="hbarre-piste"><span style={{ width: `${(c.nombre / max) * 100}%` }} /></span>
          <span className="hbarre-val"><b>{c.nombre}</b> · {fmtHa(c.surface_ha)} ha</span>
        </div>
      ))}
    </div>
  )
}

export default function TableauDeBordAdmin() {
  const { prenom } = useOutletContext()
  const { donnees: d, erreur } = useTableauDeBordAdmin(0)

  const maxSurface = Math.max(0, ...(d?.par_gouvernorat ?? []).map((g) => g.surface_ha))
  const couleurs = Object.fromEntries((d?.par_gouvernorat ?? []).map((g) => [g.pcode, degrade(maxSurface ? 0.2 + 0.8 * (g.surface_ha / maxSurface) : 0)]))
  const [aujourdhui] = useState(() => new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }))

  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">Administration · {aujourdhui}</div>
          <h1>Bonjour {prenom}</h1>
        </div>
        <Link to="/" className="btn-sec"><Icone nom="carte" taille={18} />Ouvrir la carte</Link>
        <Link to="/espace/utilisateurs" className="btn-or"><Icone nom="groupe" taille={18} />Gérer les utilisateurs</Link>
      </div>

      {erreur && <p className="bandeau-err">Serveur injoignable : les statistiques n'ont pas pu être chargées.</p>}

      <div className="kpis">
        <Indicateur icone="groupe" titre="Agriculteurs" valeur={d ? d.agriculteurs.total : '—'}
          sous={d ? `+${d.agriculteurs.nouveaux_30_jours} ces 30 derniers jours` : ' '} />
        <Indicateur icone="bouclier" titre="Comptes actifs" valeur={d ? d.agriculteurs.actifs : '—'}
          sous={d ? `${pluriel(d.agriculteurs.total - d.agriculteurs.actifs, 'désactivé')} · ${pluriel(d.administrateurs, 'administrateur')}` : ' '} />
        <Indicateur icone="ferme" titre="Exploitations" valeur={d ? d.exploitations.total : '—'}
          sous={d ? `dans ${d.exploitations.gouvernorats_couverts} / 24 gouvernorats` : ' '} />
        <Indicateur icone="surface" titre="Surface déclarée" valeur={d ? fmtHa(d.exploitations.surface_ha) : '—'} unite="ha"
          sous={d && d.exploitations.total ? `${fmt(d.exploitations.surface_ha / d.exploitations.total, 1)} ha par exploitation en moyenne` : 'aucune exploitation'} />
      </div>

      <CarteMeteo />

      <div className="grille-2">
        <section className="carte-ap">
          <div className="sec-tete">
            <h2>Inscriptions par mois</h2>
            <span className="flex" />
            <span className="sec-legende">Agriculteurs · 12 derniers mois</span>
          </div>
          <div className="sec-corps">{d ? <GraphiqueInscriptions mois={d.inscriptions_par_mois} /> : <p className="sec-vide nu">Chargement…</p>}</div>
        </section>

        <section className="carte-ap">
          <div className="sec-tete">
            <h2>Dernières inscriptions</h2>
            <span className="flex" />
            <Link to="/espace/utilisateurs" className="lien-ap">Tout voir</Link>
          </div>
          {d && !d.dernieres_inscriptions.length && <p className="sec-vide">Aucun agriculteur inscrit pour le moment.</p>}
          {d?.dernieres_inscriptions.map((u) => (
            <div key={u.id} className="ligne-pred">
              <span className="avatar petit">{((u.first_name[0] ?? u.username[0]) + (u.last_name[0] ?? '')).toUpperCase()}</span>
              <span className="flex coupe">
                <b>{[u.first_name, u.last_name].filter(Boolean).join(' ') || u.username}</b>
                <small>{u.email || u.username} · {depuis(u.date_joined)}</small>
              </span>
              <span className="val-pred petit">
                <b>{u.nombre_exploitations}</b>
                <small>{u.nombre_exploitations > 1 ? 'exploitations' : 'exploitation'}</small>
              </span>
              {!u.is_active && <span className="statut off">Désactivé</span>}
            </div>
          ))}
        </section>
      </div>

      <div className="grille-2">
        <section className="carte-ap">
          <div className="sec-tete">
            <h2>Exploitations par culture</h2>
            <span className="flex" />
            <span className="sec-legende">Nombre · surface</span>
          </div>
          <div className="sec-corps">
            {d && !d.par_culture.length && <p className="sec-vide nu">Aucune exploitation déclarée.</p>}
            {d && <BarresCultures cultures={d.par_culture} />}
          </div>
        </section>

        <section className="carte-ap pad">
          <div className="sec-tete nu"><h2>Surface par gouvernorat</h2></div>
          <div className="gouvs">
            <div>
              <MiniCarte couleurs={couleurs} defaut={VIDE} />
              {maxSurface > 0 && (
                <div className="echelle" aria-hidden="true">
                  <span className="echelle-barre" style={{ background: `linear-gradient(90deg, ${degrade(0.2)}, ${degrade(1)})` }} />
                  <span className="echelle-txt"><span>0</span><span>{fmtHa(maxSurface)} ha</span></span>
                </div>
              )}
            </div>
            <div className="gouvs-liste">
              {d && !d.par_gouvernorat.length && <p className="sec-vide nu">Aucun gouvernorat couvert pour le moment.</p>}
              {d?.par_gouvernorat.slice(0, 6).map((g) => (
                <div key={g.pcode} className="gouv">
                  <span className="carre" style={{ background: couleurs[g.pcode] }} />
                  <span className="flex">
                    <b>{g.nom}</b>
                    <small>{pluriel(g.nombre, 'exploitation')} · {fmtHa(g.surface_ha)} ha</small>
                  </span>
                  <span className="ar" lang="ar">{g.nom_ar}</span>
                </div>
              ))}
              {d && d.par_gouvernorat.length > 6 && <small className="gouvs-plus">et {pluriel(d.par_gouvernorat.length - 6, 'autre gouvernorat')}</small>}
            </div>
          </div>
        </section>
      </div>

      <EncartModeles />
    </div>
  )
}

// Encart « Modèles et prédictions » : état réel des prévisions importées.
function EncartModeles() {
  const { donnees: m } = useMetriques()
  const imp = m?.dernier_import
  const battent = m?.metriques.filter((x) => x.bat_reference).length ?? 0
  return (
    <section className="carte-ap sec-vide avec-icone grand modeles">
      <span className="vignette"><Icone nom="courbe" taille={22} epaisseur={1.4} /></span>
      <p className="flex">
        <b>Modèles et prédictions · campagne {m?.campagne ?? '…'}</b>
        {imp
          ? `${pluriel(m.metriques.length, 'culture')} prévue${m.metriques.length > 1 ? 's' : ''} · ${imp.nombre_predictions} prévisions importées le ${new Date(imp.date).toLocaleDateString('fr-FR')} · ${battent} modèle${battent > 1 ? 's' : ''} sur ${m.metriques.length} font mieux que la moyenne historique.`
          : 'Aucune prévision importée : lancez la commande importer_predictions.'}
      </p>
      <Link to="/espace/modeles" className="btn-sec">Voir les scores</Link>
    </section>
  )
}
