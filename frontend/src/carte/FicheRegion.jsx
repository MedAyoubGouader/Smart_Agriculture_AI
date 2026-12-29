import { useState } from 'react'
import {
  CLASSES, COULEURS, MENTION_ESTIMATION, MESSAGE_HISTORIQUE, aPrevisionRegionale, campagne, campagnePrevision,
  classeAffichee, culture as infosCulture, derniereAnnee, estNationale, estimationsPcode, fmt, historiqueCharge, metrique,
  moyenne, prediction, predictionNationale, predictionsChargees, sansModele, seriePcode, seuils, signe,
} from './donnees.js'
import { BadgeFiabilite, Chargement, Icone } from './elements.jsx'

const W = 360
const H = 160
const G = 34
const D = 12
const HAUT = 12
const BAS = 22
const anneePrevue = () => Number(String(campagnePrevision()).slice(5)) || null

// Historique observé du gouvernorat, les estimations du modèle des campagnes passées sans chiffre officiel
// (`est`, comptes seulement : pointillés et cercles vides), et (seulement si `pr`) la prévision avec son intervalle.
function Graphique({ serie, m, annee, pr, est }) {
  const [survol, setSurvol] = useState(null)
  const points = { ...(est ?? {}), ...serie } // l'officiel l'emporte toujours
  const annees = Object.keys(points).map(Number).sort((a, b) => a - b)
  const anPrevu = pr ? anneePrevue() : null
  const anMin = annees[0]
  const anMax = anPrevu ?? annees.at(-1)
  const cl = pr ? COULEURS[classeAffichee(pr)] ?? '#ECEFE6' : null
  const mx = Math.max(...annees.map((y) => points[y].r), pr?.borne_haute_t_ha ?? 0, m ?? 0) * 1.08 || 1
  const X = (y) => G + ((y - anMin) / (anMax - anMin || 1)) * (W - G - D)
  const Y = (v) => HAUT + (1 - v / mx) * (H - HAUT - BAS)
  // Segments entre années consécutives : trait plein entre deux valeurs officielles, pointillé dès qu'une estimation.
  const segment = (a, b) => `M${X(a).toFixed(1)},${Y(points[a].r).toFixed(1)}L${X(b).toFixed(1)},${Y(points[b].r).toFixed(1)}`
  const paires = annees.slice(1).map((b, i) => [annees[i], b])
  const plein = paires.filter(([a, b]) => !points[a].estime && !points[b].estime).map(([a, b]) => segment(a, b)).join('')
  const pointille = paires.filter(([a, b]) => points[a].estime || points[b].estime).map(([a, b]) => segment(a, b)).join('')
  const estimees = annees.filter((y) => points[y].estime)
  const pas = [0.25, 0.5, 1, 2, 5, 10, 20, 50].find((p) => mx / p <= 6) ?? 100
  const grille = []
  for (let v = 0; v < mx; v += pas) grille.push(v)
  const reperes = [...new Set([0, 1, 2, 3].map((k) => Math.round(anMin + (k * (anMax - anMin)) / 3)))]
  const anneeMarquee = annee !== 'pred' && points[annee] ? annee : null
  const derniere = annees.at(-1)

  function bouger(e) {
    const r = e.currentTarget.ownerSVGElement.getBoundingClientRect()
    const x = ((e.clientX - r.left) / r.width) * W
    const y = Math.round(anMin + ((x - G) / (W - G - D)) * (anMax - anMin))
    if (anPrevu && y >= anPrevu - 1) return setSurvol(anPrevu)
    setSurvol(points[y] ? y : null)
  }

  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} style={{ fontFamily: 'IBM Plex Sans' }} role="img"
        aria-label={pr ? 'Historique du rendement et prévision' : 'Historique du rendement observé'}>
        {grille.map((v) => (
          <g key={v}>
            <line x1={G} x2={W - D} y1={Y(v)} y2={Y(v)} stroke="rgba(255,255,255,.06)" />
            <text x={G - 6} y={Y(v) + 3.5} textAnchor="end" fill="#7E8977" fontSize="10">{fmt(v, pas < 1 ? 2 : 0)}</text>
          </g>
        ))}
        {m != null && (
          <>
            <line x1={G} x2={W - D} y1={Y(m)} y2={Y(m)} stroke="#A9B3A2" strokeDasharray="4 3" strokeWidth="1" />
            <text x={G + 4} y={Y(m) - 4} fill="#A9B3A2" fontSize="9.5">moyenne officielle</text>
          </>
        )}
        <path d={plein} fill="none" stroke="#E6E9DF" strokeWidth="1.5" strokeLinejoin="round" />
        {pointille && <path d={pointille} fill="none" stroke="#E6E9DF" strokeWidth="1.3" strokeDasharray="2.5 2.5" opacity="0.8" />}
        {annees.length < 12 && annees.filter((y) => !points[y].estime).map((y) => <circle key={y} cx={X(y)} cy={Y(points[y].r)} r="2" fill="#E6E9DF" />)}
        {estimees.map((y) => (
          <g key={y}>
            {points[y].bb != null && <line x1={X(y)} x2={X(y)} y1={Y(points[y].bh)} y2={Y(points[y].bb)} stroke="rgba(230,233,223,.3)" strokeWidth="1" />}
            <circle cx={X(y)} cy={Y(points[y].r)} r="2.6" fill="#0E1611" stroke="#E6E9DF" strokeWidth="1.2" />
          </g>
        ))}
        {pr && (
          <>
            <line x1={X(derniere)} y1={Y(points[derniere].r)} x2={X(anPrevu)} y2={Y(pr.rendement_predit_t_ha)} stroke={cl} strokeDasharray="3 2" strokeWidth="1.5" />
            <line x1={X(anPrevu)} x2={X(anPrevu)} y1={Y(pr.borne_haute_t_ha)} y2={Y(pr.borne_basse_t_ha)} stroke={cl} strokeWidth="2" />
            <line x1={X(anPrevu) - 4} x2={X(anPrevu) + 4} y1={Y(pr.borne_haute_t_ha)} y2={Y(pr.borne_haute_t_ha)} stroke={cl} strokeWidth="2" />
            <line x1={X(anPrevu) - 4} x2={X(anPrevu) + 4} y1={Y(pr.borne_basse_t_ha)} y2={Y(pr.borne_basse_t_ha)} stroke={cl} strokeWidth="2" />
            <circle cx={X(anPrevu)} cy={Y(pr.rendement_predit_t_ha)} r="5" fill={cl} stroke="#0E1611" strokeWidth="2" />
          </>
        )}
        {anneeMarquee && (
          <>
            <line x1={X(anneeMarquee)} x2={X(anneeMarquee)} y1={HAUT} y2={H - BAS} stroke="rgba(244,235,214,.5)" />
            <circle cx={X(anneeMarquee)} cy={Y(points[anneeMarquee].r)} r="3.5" fill="#F4EBD6" />
          </>
        )}
        {reperes.map((y) => (
          <text key={y} x={X(y)} y={H - 6} textAnchor="middle" fill="#7E8977" fontSize="10">{y}</text>
        ))}
        {survol != null && <line x1={X(survol)} x2={X(survol)} y1={HAUT} y2={H - BAS} stroke="rgba(244,235,214,.35)" />}
        <rect x={G} y={HAUT} width={W - G - D} height={H - HAUT - BAS} fill="transparent" onMouseMove={bouger} onMouseLeave={() => setSurvol(null)} />
      </svg>
      <div className="hv num">
        {survol != null && (survol === anPrevu
          ? `Prévision ${campagnePrevision()} · ${fmt(pr.rendement_predit_t_ha)} t/ha`
          : `${campagne(survol)} · ${fmt(points[survol].r)} t/ha${points[survol].estime ? ' · estimation du modèle' : ''}`)}
      </div>
      {estimees.length > 0 && (
        <div className="legende-estime">
          <span className="motif-estime-graph" aria-hidden="true" /> Pointillés et cercles vides : {MENTION_ESTIMATION.toLowerCase()}
          {' '}(campagnes {campagne(estimees[0])}{estimees.length > 1 ? ` → ${campagne(estimees.at(-1))}` : ''} sans statistique officielle publiée).
        </div>
      )}
    </div>
  )
}

function DernieresCampagnes({ serie, m }) {
  const annees = Object.keys(serie).map(Number).sort((a, b) => a - b).slice(-3)
  return (
    <div className="sec">
      <h4>{annees.length} dernières campagnes observées</h4>
      <table className="mt num">
        <thead><tr><th>Campagne</th><th>Rendement</th><th>vs moyenne</th></tr></thead>
        <tbody>
          {annees.map((y) => (
            <tr key={y}>
              <td>{campagne(y)}</td>
              <td>{fmt(serie[y].r)} t/ha</td>
              <td style={{ color: 'var(--mut)' }}>{m ? signe(((serie[y].r - m) / m) * 100) : '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function SansHistorique({ C }) {
  return (
    <p className="notice">
      Pas de rendement officiel exploitable pour {C.nom.toLowerCase()} dans ce gouvernorat (culture absente, séries
      trop lacunaires, ou valeurs signalées comme douteuses dans les sources).
    </p>
  )
}

// Fiche « historique » : uniquement des valeurs observées (visiteur, ou campagne passée choisie sur la frise).
function CorpsHistorique({ culture, pcode, annee, verrou, onVerrou }) {
  const C = infosCulture(culture)
  if (!historiqueCharge(culture) && C.historique) return <Chargement />
  const serie = seriePcode(culture, pcode)
  const est = estimationsPcode(culture, pcode)
  const m = moyenne(culture, pcode)
  const y = annee === 'pred' ? derniereAnnee(culture) : annee
  const v = serie?.[y]?.r
  const e = v == null ? est?.[y] : null
  return (
    <>
      {/* Culture sans modèle : le message prend la place de la prévision (connecté ou non). */}
      {sansModele(culture) && (
        <div className="sans-modele">
          <span className="clsb na">Pas de prévision</span>
          <p className="notice">{MESSAGE_HISTORIQUE}</p>
        </div>
      )}
      {!serie ? <SansHistorique C={C} /> : (
        <>
          <div>
            <div className="lbl">{e ? 'Rendement estimé' : 'Rendement observé'} · {C.nom} · {campagne(y)}</div>
            {v != null ? (
              <>
                <div className="big num" style={{ marginTop: 8 }}>{fmt(v)}<small>t/ha</small></div>
                <div className="ci num">
                  {m ? `${signe(((v - m) / m) * 100)} par rapport à la moyenne officielle du gouvernorat (${fmt(m)} t/ha)` : ''}
                </div>
              </>
            ) : e ? (
              <>
                <div className="big num estime" style={{ marginTop: 8 }}>{fmt(e.r)}<small>t/ha</small></div>
                <div className="ci num">
                  Intervalle à 80 % : [{fmt(e.bb)} – {fmt(e.bh)}] t/ha
                  {m ? ` · ${signe(((e.r - m) / m) * 100)} vs moyenne officielle (${fmt(m)} t/ha)` : ''}
                </div>
                <p className="notice" style={{ marginTop: 10 }}>
                  {MENTION_ESTIMATION} : pas de statistique officielle publiée pour {campagne(y)} dans ce gouvernorat,
                  valeur calculée par le modèle ({e.version}) avec le climat réel de la campagne.
                </p>
              </>
            ) : (
              <p className="notice" style={{ marginTop: 8 }}>Pas de valeur officielle pour cette campagne.</p>
            )}
          </div>
          <div className="sec">
            <h4>{est ? 'Historique officiel et estimations du modèle' : 'Historique officiel'}</h4>
            <Graphique serie={serie} m={m} annee={y} est={est} />
          </div>
          <DernieresCampagnes serie={serie} m={m} />
        </>
      )}
      {verrou && (
        <button type="button" className="verrou-fiche" onClick={onVerrou}>
          <Icone nom="cadenas" taille={18} />
          <span>
            <b>Prévision {campagnePrevision()}</b>
            Connectez-vous pour voir le rendement prédit, son intervalle et le risque de faible rendement.
          </span>
        </button>
      )}
    </>
  )
}

function Modele({ culture }) {
  const mq = metrique(culture)
  if (!mq) return null
  return (
    <div className="sec">
      <h4>Modèle</h4>
      <p className="ci num" style={{ marginTop: 0 }}>
        {mq.version_modele} · erreur moyenne {fmt(mq.mae, 3)} {mq.version_modele === 'dattes_v1' ? 'sur l’indice' : 't/ha'} (testé sur {mq.annees_test})
        {mq.bat_reference === false && ' · ne fait pas mieux que la moyenne historique sur le test'}
      </p>
    </div>
  )
}

function CorpsPrevision({ culture, pcode }) {
  const C = infosCulture(culture)
  if (!predictionsChargees(culture) || (C.historique && !historiqueCharge(culture))) return <Chargement />
  const serie = seriePcode(culture, pcode)
  const m = moyenne(culture, pcode)

  if (estNationale(culture)) {
    const n = predictionNationale(culture)
    return (
      <>
        <div>
          <BadgeFiabilite rel={1} />
          <div className="lbl" style={{ marginTop: 16 }}>Prévision nationale · {C.nom} · {campagnePrevision()}</div>
          <div className="big num" style={{ marginTop: 8 }}>{fmt(n?.rendement_predit_t_ha)}<small>t/ha</small></div>
          {n?.borne_basse_t_ha != null && <div className="ci num">Intervalle à 80 % : [{fmt(n.borne_basse_t_ha)} – {fmt(n.borne_haute_t_ha)}] t/ha</div>}
          <p className="notice" style={{ marginTop: 12 }}>Une seule valeur pour toute la Tunisie : pas de prévision propre à ce gouvernorat.</p>
        </div>
        <Modele culture={culture} />
      </>
    )
  }

  const pr = prediction(culture, pcode)
  const k = classeAffichee(pr)
  if (!aPrevisionRegionale(culture) || k === 'na') {
    return (
      <>
        <div>
          <span className="clsb na">Pas de prédiction fiable</span>
          <p className="notice" style={{ marginTop: 12 }}>
            {!pr
              ? `Pas de prévision de ${C.nom.toLowerCase()} pour ce gouvernorat : la culture y est absente ou les données sont insuffisantes.`
              : "Le modèle ne donne pas de prévision fiable ici (pas de moyenne historique officielle utilisable pour comparer)."}
          </p>
        </div>
        {serie && (
          <div className="sec">
            <h4>Historique officiel</h4>
            <Graphique serie={serie} m={m} annee="pred" est={estimationsPcode(culture, pcode)} />
          </div>
        )}
      </>
    )
  }

  if (pr.version_modele === 'dattes_v1') {
    return (
      <>
        <div className="lbl">Dattes · écart régional prévu · {campagnePrevision()}</div>
        <div className="big num">{signe(pr.ecart_moyenne_pct, 1)}</div>
        <p className="notice">Écart indicatif par rapport à la moyenne du gouvernorat. Le fichier ne permet pas d’établir un rendement par hectare.</p>
        <Modele culture={culture} />
      </>
    )
  }
  const r = pr.proba_faible_rendement == null ? null : pr.proba_faible_rendement * 100
  const seuil = seuils(culture)
  return (
    <>
      <div>
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <span className={`clsb ${k}`}>
            <span className="dot" style={{ background: '#0F1510', opacity: 0.35, width: 6, height: 6 }} />
            {CLASSES[k]}
          </span>
          <BadgeFiabilite rel={C.rel} />
        </div>
        {C.rel === 2 && <p className="notice" style={{ marginTop: 12 }}>Estimation indicative : séries courtes et modèle provisoire.</p>}
        <div className="lbl" style={{ marginTop: 16 }}>Rendement prédit · {C.nom} · {campagnePrevision()}</div>
        <div className="big num" style={{ marginTop: 8 }}>{fmt(pr.rendement_predit_t_ha)}<small>t/ha</small></div>
        <div className="ci num">
          Intervalle à {fmt(seuil.confiance * 100, 0)} % : [{fmt(pr.borne_basse_t_ha)} – {fmt(pr.borne_haute_t_ha)}] t/ha
          {pr.ecart_moyenne_pct != null && ` · ${signe(pr.ecart_moyenne_pct)} vs moyenne du gouvernorat`}
        </div>
      </div>
      {r != null && (
        <div className="sec">
          <h4>Risque de faible rendement<span style={{ marginLeft: 'auto', color: 'var(--text)', fontFamily: 'var(--fb)' }} className="num">{fmt(r, 0)} %</span></h4>
          <div className="gauge">
            <span style={{ width: '25%', background: 'var(--good)', borderRadius: '4px 0 0 4px' }} />
            <span style={{ width: '25%', background: 'var(--mid)' }} />
            <span style={{ width: '50%', background: 'var(--low)', borderRadius: '0 4px 4px 0' }} />
            <i className="mk" style={{ left: `calc(${r}% - 1.5px)` }} />
          </div>
          <div className="gax num">
            <span>0</span><span style={{ marginLeft: '18%' }}>25</span><span style={{ marginLeft: '18%' }}>50</span><span style={{ marginLeft: 'auto' }}>100 %</span>
          </div>
          <div style={{ fontSize: 12, color: 'var(--dim)', marginTop: 6 }}>
            Probabilité d'un rendement inférieur à {fmt(seuil.faible * 100, 0)} % de la moyenne
            {pr.moyenne_historique_t_ha != null && ` (${fmt(seuil.faible * pr.moyenne_historique_t_ha)} t/ha)`}
          </div>
        </div>
      )}
      {serie && (
        <>
          <div className="sec">
            <h4>Historique officiel et prévision</h4>
            <Graphique serie={serie} m={m} annee="pred" pr={pr} est={estimationsPcode(culture, pcode)} />
          </div>
          <DernieresCampagnes serie={serie} m={m} />
        </>
      )}
      <Modele culture={culture} />
    </>
  )
}

export default function FicheRegion({ pcode, region, culture, annee, prevision, cultureComparee, onFermer, onComparer, onVerrou }) {
  // Connecté + campagne à venir : la prévision ; sinon (visiteur, ou campagne passée) : l'historique officiel.
  // Une culture sans modèle n'a que son historique, même connecté (et rien à déverrouiller pour un visiteur).
  const sans = sansModele(culture)
  const montrePrevision = prevision && annee === 'pred' && !sans
  return (
    <aside className="ui fiche glass" aria-label={`Fiche région ${region?.nom ?? ''}`}>
      <div className="fi-h">
        <div style={{ flex: 1 }}>
          <div className="lbl" style={{ marginBottom: 6 }}>Fiche région</div>
          <h3>{region?.nom}</h3>
          <div className="ar">ولاية {region?.nom_ar}</div>
        </div>
        <button type="button" className="ibtn" title="Fermer" onClick={onFermer}><Icone nom="croix" /></button>
      </div>
      <div className="fi-b">
        {montrePrevision
          ? <CorpsPrevision culture={culture} pcode={pcode} />
          : <CorpsHistorique culture={culture} pcode={pcode} annee={annee} verrou={!prevision && !sans} onVerrou={onVerrou} />}
      </div>
      <div className="fi-f">
        <button type="button" className="btn-gold" style={{ justifyContent: 'center' }} disabled={cultureComparee === culture} onClick={onComparer}>
          <Icone nom="partage" />Comparer avec {infosCulture(cultureComparee).nom.toLowerCase()}
        </button>
        <div className="disc">
          <Icone nom="info" taille={15} style={{ flex: 'none', marginTop: 1 }} />
          {montrePrevision
            ? "Estimation issue d'un modèle statistique, non une garantie. Historique : DGEDA, CRDA."
            : 'Valeurs observées : statistiques agricoles officielles (DGEDA, CRDA).'}
        </div>
      </div>
    </aside>
  )
}
