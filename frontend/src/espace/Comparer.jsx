import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  MESSAGE_HISTORIQUE, aHistorique, assurer, chargerCatalogue, codesCultures, culture as infosCulture, erreurChargement,
  historiqueCharge, moyenne as moyenneHistorique, pret, sansModele, seriePcode, useDonnees,
} from '../carte/donnees.js'
import {
  CLE_CLASSE, avantage, etendueAnnees, pourcentSigne, previsionRelative, previsionUtilisable, resume, serieRelative,
} from './comparaison.js'
import { useExploitations, usePrevisionsGouvernorat, useReferentiels } from './donnees.js'
import { fmt, fmtHa, fmtProduction, production } from './format.js'
import { Icone } from './icones.jsx'
import { CLASSES, NIVEAUX, libellePrevision } from './predictions.js'
import { Pastille } from './TableauDeBord.jsx'
import { traceCulture } from './traces.js'

// Couleurs d'identité des deux cultures (graphique, barres) : bleu et magenta, distinctes des couleurs de classe
// (vert / ambre / rouge) et lisibles par les daltoniens (palette vérifiée).
const COULEURS = { a: '#2370cd', b: '#e24d8b' }
const lireNombre = (texte) => parseFloat(String(texte).replace(/\s/g, '').replace(',', '.'))
const campagneDe = (annee) => `${annee - 1}-${annee}`

/*
 * « Comparer des cultures » : deux cultures dans un même gouvernorat, sur des indicateurs relatifs
 * (écart à la moyenne, risque, classe), jamais en t/ha face à face. Choix gardés dans l'URL
 * (?region=TN22&a=ble_dur&b=orge) pour partager ou recharger la page.
 * Données : API existantes (prévisions du gouvernorat, catalogue et historique de la carte).
 */
export default function Comparer() {
  const [params, setParams] = useSearchParams()
  const { referentiels, erreur: erreurReferentiels } = useReferentiels()
  const { donnees: fermes } = useExploitations(0)
  useDonnees()
  useEffect(() => { chargerCatalogue() }, [])
  const [surface, setSurface] = useState('')

  const gouvernorats = referentiels?.gouvernorats ?? []
  const region = params.get('region') || fermes?.[0]?.gouvernorat || gouvernorats[0]?.pcode || ''
  const nomRegion = gouvernorats.find((g) => g.pcode === region)?.nom ?? region

  const { donnees: reponse, erreur: erreurPrevisions } = usePrevisionsGouvernorat(region)
  const previsions = reponse?.pcode === region ? reponse : null
  const parCulture = useMemo(
    () => new Map((previsions?.predictions ?? []).map((p) => [p.culture.code, p])),
    [previsions],
  )

  // Cultures sans ligne de prévision ici : on regarde leur historique (chargé une fois par culture, puis gardé).
  const codes = pret() ? codesCultures() : []
  const aVerifier = previsions ? codes.filter((c) => !parCulture.has(c) && aHistorique(c)) : []
  const cleVerif = aVerifier.join(',')
  useEffect(() => { if (cleVerif) assurer(cleVerif.split(','), false) }, [cleVerif])
  const listeEnCours = !previsions || aVerifier.some((c) => !historiqueCharge(c))
  const disponibles = codes.filter((c) => parCulture.has(c) || (historiqueCharge(c) && seriePcode(c, region)))

  // Culture A / B : celles de l'URL si elles existent ici, sinon la culture d'une exploitation du gouvernorat,
  // puis les cultures avec une prévision fiable.
  const utilisable = (c) => previsionUtilisable(parCulture.get(c))
  const ordre = [...disponibles].sort((x, y) => utilisable(y) - utilisable(x))
  const garder = (c) => c && (disponibles.includes(c) || (listeEnCours && codes.includes(c)))
  const fermeIci = fermes?.find((f) => f.gouvernorat === region)?.culture
  const a = garder(params.get('a')) ? params.get('a') : disponibles.includes(fermeIci) ? fermeIci : ordre[0]
  const b = garder(params.get('b')) && params.get('b') !== a ? params.get('b') : ordre.find((c) => c !== a)
  useEffect(() => { if (a || b) assurer([a, b], false) }, [a, b])

  const choisir = (changements) => setParams({ region, ...(a && { a }), ...(b && { b }), ...changements }, { replace: true })
  function choisirCulture(cote, code) {
    const actuel = { a, b }
    const autreCote = cote === 'a' ? 'b' : 'a'
    // Même culture des deux côtés : on échange A et B plutôt que d'afficher deux fois la même culture.
    choisir(code === actuel[autreCote] ? { [cote]: code, [autreCote]: actuel[cote] } : { [cote]: code })
  }

  const s = surface.trim() ? lireNombre(surface) : null
  const surfaceInvalide = s != null && !(s > 0)
  const campagne = previsions?.campagne ?? '…'
  const anneePrevision = previsions?.campagne ? Number(previsions.campagne.split('-')[1]) : null

  const cote = (code, cle) => {
    if (!code) return null
    const c = infosCulture(code)
    const p = parCulture.get(code) ?? null
    return {
      cle, code, couleur: COULEURS[cle], nom: c.nom, categorie: c.categorie, niveau: p?.niveau ?? c.niveau,
      batReference: c.prevision?.bat_reference, prevision: p, historique: sansModele(code),
      serie: serieRelative(seriePcode(code, region), moyenneHistorique(code, region)),
      historiqueCharge: !aHistorique(code) || historiqueCharge(code),
    }
  }
  const A = cote(a, 'a')
  const B = cote(b, 'b')
  const erreur = erreurReferentiels || erreurPrevisions || erreurChargement() === 'reseau'

  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">Campagne {libellePrevision(campagne)} · prévision et historique officiel</div>
          <h1>Comparer des cultures</h1>
        </div>
      </div>

      {erreur && <p className="bandeau-err">Serveur injoignable : les données n'ont pas pu être chargées.</p>}

      <section className="carte-ap cmp-controles">
        <label className="champ">
          <span>Gouvernorat</span>
          <select className="saisie" value={region} onChange={(e) => choisir({ region: e.target.value })}>
            {gouvernorats.map((g) => <option key={g.pcode} value={g.pcode}>{g.nom}</option>)}
          </select>
        </label>
        <ChoixCulture
          libelle="Culture A" couleur={COULEURS.a} valeur={a} autre={b} codes={disponibles} enCours={listeEnCours}
          parCulture={parCulture} onChange={(c) => choisirCulture('a', c)}
        />
        <button
          type="button" className="btn-icone cmp-echange" title="Échanger A et B" aria-label="Échanger les cultures A et B"
          onClick={() => choisir({ a: b, b: a })} disabled={!a || !b}
        >
          <Icone d="M7 7h11l-3-3M17 17H6l3 3" taille={18} epaisseur={1.7} />
        </button>
        <ChoixCulture
          libelle="Culture B" couleur={COULEURS.b} valeur={b} autre={a} codes={disponibles} enCours={listeEnCours}
          parCulture={parCulture} onChange={(c) => choisirCulture('b', c)}
        />
        <label className="champ cmp-surface">
          <span>Surface <em>· facultatif</em></span>
          <span className={'saisie unite' + (surfaceInvalide ? ' err' : '')}>
            <input value={surface} onChange={(e) => setSurface(e.target.value)} inputMode="decimal" placeholder="—" />
            <span>ha</span>
          </span>
        </label>
      </section>
      {surfaceInvalide && <p className="msg-err">Surface en hectares, supérieure à 0 (ou laissez vide).</p>}

      {!previsions && !erreur && <p className="sec-vide nu">Chargement des données du gouvernorat…</p>}
      {previsions && !listeEnCours && disponibles.length === 0 && (
        <section className="carte-ap sec-vide avec-icone grand">
          <span className="vignette ambre"><Icone nom="info" taille={20} /></span>
          <p><b>Rien à comparer à {nomRegion}</b>Aucune culture n'a de prévision ni d'historique officiel dans ce gouvernorat.</p>
        </section>
      )}
      {previsions && disponibles.length === 1 && !listeEnCours && (
        <p className="sec-vide nu">Une seule culture a des données à {nomRegion} : choisissez un autre gouvernorat pour comparer.</p>
      )}

      {previsions && A && B && (
        <>
          <p className="cmp-resume">
            {resume({ gouvernorat: nomRegion, campagne, a: A, b: B })}
          </p>

          <div className="cmp-colonnes">
            <Colonne c={A} nomRegion={nomRegion} surface={surfaceInvalide ? null : s} />
            <Colonne c={B} nomRegion={nomRegion} surface={surfaceInvalide ? null : s} />
          </div>

          <FaceAFace A={A} B={B} />

          <section className="carte-ap pad">
            <div className="sec-tete nu">
              <h2>Historique à {nomRegion}</h2>
              <span className="sec-legende">en % de la moyenne de chaque culture · 100 = année normale</span>
            </div>
            {!A.historiqueCharge || !B.historiqueCharge ? (
              <p className="aide-champ">Chargement de l'historique…</p>
            ) : (
              <GraphiqueRelatif cotes={[A, B]} anneePrevision={anneePrevision} campagne={campagne} />
            )}
          </section>

          <p className="sec-note nu">
            Estimation issue d'un modèle statistique, non une garantie. Les rendements de cultures différentes ne se comparent
            pas en t/ha (une tomate donne des dizaines de t/ha, une céréale quelques t/ha) : chaque culture est comparée à sa
            propre moyenne dans le gouvernorat. Sources : statistiques agricoles officielles (DGEDA, CRDA), climat CHIRPS et NASA POWER.
          </p>
        </>
      )}
    </div>
  )
}

function ChoixCulture({ libelle, couleur, valeur, autre, codes, enCours, parCulture, onChange }) {
  return (
    <label className="champ">
      <span className="cmp-etiq"><i style={{ background: couleur }} />{libelle}</span>
      <select className="saisie" value={valeur ?? ''} onChange={(e) => onChange(e.target.value)} disabled={!codes.length}>
        {!codes.length && <option value="">{enCours ? 'Chargement…' : 'Aucune culture'}</option>}
        {valeur && !codes.includes(valeur) && <option value={valeur}>{infosCulture(valeur).nom}</option>}
        {codes.map((code) => (
          <option key={code} value={code}>
            {infosCulture(code).nom}
            {code === autre ? ' (déjà choisie)' : previsionUtilisable(parCulture.get(code)) ? '' : ' · historique'}
          </option>
        ))}
      </select>
    </label>
  )
}

function Colonne({ c, nomRegion, surface }) {
  const p = c.prevision
  const ok = previsionUtilisable(p)
  const K = CLASSES[ok ? CLE_CLASSE[p.classe] : 'na']
  const dernier = c.serie.points.at(-1)
  const prod = ok && surface ? [p.rendement_predit_t_ha, p.borne_basse_t_ha, p.borne_haute_t_ha].map((v) => (v == null ? null : production(v, surface))) : null
  const sansDonnees = !p && !c.serie.points.length

  return (
    <section className="carte-ap cmp-col" style={{ '--serie': c.couleur }}>
      <div className="cmp-col-tete">
        <span className="vignette"><Icone d={traceCulture(c.code, c.categorie)} taille={22} epaisseur={1.4} /></span>
        <span className="flex coupe">
          <b>{c.nom}</b>
          <small>{nomRegion}</small>
        </span>
        <span className="badge-fiab">{NIVEAUX[c.niveau] ?? c.niveau}</span>
      </div>

      {sansDonnees && (
        <p className="sec-vide nu">Ni prévision ni historique officiel pour cette culture dans ce gouvernorat.</p>
      )}

      {ok ? (
        <div className="cmp-prev">
          <div className="cmp-etiquette">Rendement prévu {p.nationale ? '(Tunisie entière)' : ''}</div>
          <div className="cmp-val">{fmt(p.rendement_predit_t_ha)}<small>t/ha</small></div>
          {p.borne_basse_t_ha != null && (
            <div className="cmp-ic">Intervalle à 80 % : [{fmt(p.borne_basse_t_ha)} – {fmt(p.borne_haute_t_ha)}] t/ha</div>
          )}
          <div className="cmp-pastilles"><Pastille classe={K} /></div>
        </div>
      ) : !sansDonnees && (
        <div className="cmp-sans-prev">
          <Icone nom="info" taille={18} />
          <span>
            {c.historique ? (
              <><b>Pas de prévision pour cette culture</b>{MESSAGE_HISTORIQUE}</>
            ) : (
              <><b>Pas de prévision fiable pour ce gouvernorat</b>Seul l'historique officiel est affiché.</>
            )}
          </span>
        </div>
      )}

      <dl className="cmp-lignes">
        {ok && (
          <>
            <div><dt>Moyenne {p.nationale ? 'nationale' : 'du gouvernorat'}</dt><dd>{fmt(p.moyenne_historique_t_ha)} t/ha</dd></div>
            <div><dt>Écart à la moyenne</dt><dd>{pourcentSigne(p.ecart_moyenne_pct)}</dd></div>
            <div>
              <dt>Risque de faible rendement</dt>
              <dd>{p.proba_faible_rendement == null ? '—' : `${fmt(p.proba_faible_rendement * 100, 0)} %`}</dd>
            </div>
            {prod && (
              <div>
                <dt>Production estimée · {fmtHa(surface)} ha</dt>
                <dd>{fmtProduction(prod[0])} t{prod[1] != null && <small>[{fmtProduction(prod[1])} – {fmtProduction(prod[2])}] t</small>}</dd>
              </div>
            )}
          </>
        )}
        {!ok && c.serie.moyenne != null && (
          <div><dt>Moyenne observée</dt><dd>{fmt(c.serie.moyenne)} {c.serie.unite}</dd></div>
        )}
        {dernier && (
          <div>
            <dt>Dernière campagne observée ({campagneDe(dernier.annee)})</dt>
            <dd>{fmt(dernier.valeur)} {c.serie.unite}{dernier.pct != null && <small>{fmt(dernier.pct, 0)} % de la moyenne</small>}</dd>
          </div>
        )}
      </dl>

      {(p?.nationale || c.niveau === 'regional_indicatif' || (ok && c.batReference === false) || c.serie.unite === 't') && (
        <ul className="cmp-avert">
          {p?.nationale && <li>Valeur pour toute la Tunisie, pas pour le gouvernorat (pas de modèle régional).</li>}
          {c.niveau === 'regional_indicatif' && <li>Estimation indicative : séries courtes, à prendre avec prudence.</li>}
          {ok && c.batReference === false && <li>Sur les années de test, le modèle ne fait pas mieux que la moyenne passée.</li>}
          {c.serie.unite === 't' && <li>Historique publié en production (tonnes), sans rendement à l'hectare.</li>}
        </ul>
      )}
    </section>
  )
}

// Indicateurs relatifs côte à côte : ce sont eux qui disent laquelle s'annonce le mieux cette année.
function FaceAFace({ A, B }) {
  const okA = previsionUtilisable(A.prevision)
  const okB = previsionUtilisable(B.prevision)
  if (!okA && !okB) return null
  const ecarts = [A, B].map((c) => (previsionUtilisable(c.prevision) ? c.prevision.ecart_moyenne_pct : null))
  const borne = Math.max(30, ...ecarts.filter((e) => e != null).map((e) => Math.ceil(Math.abs(e) / 10) * 10))
  const gagnant = avantage(A.prevision, B.prevision)

  return (
    <section className="carte-ap pad">
      <div className="sec-tete nu">
        <h2>Laquelle s'annonce le mieux ?</h2>
        <span className="sec-legende">comparaison relative, chaque culture face à sa propre moyenne</span>
      </div>
      <div className="face">
        <div className="face-titre">Écart à la moyenne</div>
        {[A, B].map((c, i) => (
          <LigneEcart key={c.cle} c={c} ecart={ecarts[i]} borne={borne} />
        ))}
        <div className="face-axe"><span>−{borne} %</span><span>moyenne</span><span>+{borne} %</span></div>

        <div className="face-titre">Risque de faible rendement</div>
        {[A, B].map((c) => {
          const ok = previsionUtilisable(c.prevision) && c.prevision.proba_faible_rendement != null
          const r = ok ? c.prevision.proba_faible_rendement * 100 : null
          return (
            <div key={c.cle} className="face-ligne">
              <span className="face-nom"><i style={{ background: c.couleur }} />{c.nom}</span>
              <span className="face-piste">
                {ok ? <span style={{ width: `${Math.max(r, 1)}%`, background: c.couleur }} /> : <em>pas de prévision</em>}
              </span>
              <b>{ok ? `${fmt(r, 0)} %` : '—'}</b>
            </div>
          )
        })}
      </div>
      <p className="face-verdict">
        {gagnant === 'a' && <>Avantage relatif cette année : <b>{A.nom}</b> ({pourcentSigne(ecarts[0])} par rapport à sa moyenne, contre {pourcentSigne(ecarts[1])}).</>}
        {gagnant === 'b' && <>Avantage relatif cette année : <b>{B.nom}</b> ({pourcentSigne(ecarts[1])} par rapport à sa moyenne, contre {pourcentSigne(ecarts[0])}).</>}
        {gagnant === 'egal' && <>Les deux cultures s'annoncent <b>au coude à coude</b> par rapport à leur moyenne (moins de 5 points d'écart).</>}
        {gagnant == null && <>Une seule des deux cultures a une prévision fiable : pas de verdict possible.</>}
        {' '}Avantage relatif ne veut pas dire production plus grande : les t/ha des deux cultures ne se comparent pas.
      </p>
    </section>
  )
}

function LigneEcart({ c, ecart, borne }) {
  const largeur = ecart == null ? 0 : (Math.min(Math.abs(ecart), borne) / borne) * 50
  return (
    <div className="face-ligne">
      <span className="face-nom"><i style={{ background: c.couleur }} />{c.nom}</span>
      <span className="face-piste centre">
        <i className="face-zero" />
        {ecart == null ? <em>pas de prévision</em> : (
          <span style={{ background: c.couleur, width: `${largeur}%`, left: ecart >= 0 ? '50%' : `${50 - largeur}%` }} />
        )}
      </span>
      <b>{pourcentSigne(ecart)}</b>
    </div>
  )
}

// Marge droite large : les étiquettes directes (nom des cultures) se placent après la prévision.
const L = 680, H = 250, G = 46, D = 560, HAUT = 16, BAS = 212

function GraphiqueRelatif({ cotes, anneePrevision, campagne }) {
  const [survol, setSurvol] = useState(null)
  const zone = useRef(null)
  const prevs = cotes.map((c) => previsionRelative(c.prevision))
  const avecPrev = prevs.some(Boolean)
  const etendue = etendueAnnees(cotes.map((c) => c.serie), avecPrev ? anneePrevision : null)
  if (!etendue || cotes.every((c) => !c.serie.points.length)) {
    return <p className="aide-champ">Pas d'historique officiel pour ces cultures dans ce gouvernorat.</p>
  }

  const valeurs = [100, ...cotes.flatMap((c) => c.serie.points.map((p) => p.pct)), ...prevs.flatMap((p) => (p ? [p.pct, p.haut ?? p.pct] : []))]
  const yMax = Math.min(300, Math.ceil(Math.max(...valeurs.filter((v) => v != null)) / 50) * 50)
  const { debut, fin } = etendue
  const x = (a) => G + (fin === debut ? 0.5 : (a - debut) / (fin - debut)) * (D - G)
  const y = (v) => BAS - (Math.min(v, yMax) / yMax) * (BAS - HAUT)
  const graduations = Array.from({ length: yMax / 50 + 1 }, (_, i) => i * 50)
  const reperes = [...new Set([debut, Math.round((debut + fin) / 2), fin])]

  const morceaux = (points) => points.reduce((acc, p, i) => {
    if (i === 0 || p.annee - points[i - 1].annee > 1) acc.push([])
    acc[acc.length - 1].push(p)
    return acc
  }, [])

  // Étiquettes directes en bout de série, écartées si elles se chevauchent.
  const etiquettes = cotes.map((c, i) => {
    const prev = prevs[i]
    const dernier = c.serie.points.at(-1)
    if (prev && anneePrevision) return { x: x(anneePrevision) + 10, y: y(prev.pct) }
    return dernier ? { x: x(dernier.annee) + 8, y: y(dernier.pct ?? 0) } : null
  })
  if (etiquettes[0] && etiquettes[1] && Math.abs(etiquettes[0].y - etiquettes[1].y) < 14) {
    const haut = etiquettes[0].y <= etiquettes[1].y ? 0 : 1
    etiquettes[haut].y -= 7
    etiquettes[1 - haut].y += 7
  }

  function bouger(evt) {
    const boite = zone.current.getBoundingClientRect()
    const annee = Math.round(debut + (((evt.clientX - boite.left) / boite.width) * L - G) / (D - G) * (fin - debut))
    setSurvol(Math.min(fin, Math.max(debut, annee)))
  }

  const bulle = survol == null ? null : cotes.map((c, i) => {
    if (avecPrev && survol === anneePrevision && prevs[i]) {
      return { c, texte: `prévision ${fmt(c.prevision.rendement_predit_t_ha)} t/ha · ${fmt(prevs[i].pct, 0)} %` }
    }
    const p = c.serie.points.find((q) => q.annee === survol)
    return { c, texte: p ? `${fmt(p.valeur)} ${c.serie.unite} · ${p.pct == null ? '—' : fmt(p.pct, 0) + ' %'}` : 'pas de donnée' }
  })

  return (
    <div className="graphe-pred">
      <svg ref={zone} viewBox={`0 0 ${L} ${H}`} onMouseMove={bouger} onMouseLeave={() => setSurvol(null)} role="img"
        aria-label={`Rendements de ${cotes.map((c) => c.nom).join(' et ')} en % de leur moyenne, de ${debut} à ${fin}`}>
        {graduations.map((g) => (
          <g key={g}>
            <line x1={G} x2={D} y1={y(g)} y2={y(g)} stroke="#EFECE4" />
            <text x={G - 8} y={y(g) + 4} textAnchor="end" className="axe">{g}</text>
          </g>
        ))}
        {reperes.map((a) => <text key={a} x={x(a)} y={H - 14} textAnchor="middle" className="axe">{a}</text>)}
        <line x1={G} x2={D} y1={y(100)} y2={y(100)} stroke="#7A8577" strokeDasharray="5 4" />
        {survol != null && <line x1={x(survol)} x2={x(survol)} y1={HAUT} y2={BAS} stroke="#17211B" strokeOpacity=".25" />}
        {cotes.map((c) => morceaux(c.serie.points.filter((p) => p.pct != null)).map((m) => (
          m.length > 1
            ? <polyline key={c.cle + m[0].annee} points={m.map((p) => `${x(p.annee)},${y(p.pct)}`).join(' ')} fill="none" stroke={c.couleur} strokeWidth="2" strokeLinejoin="round" />
            : <circle key={c.cle + m[0].annee} cx={x(m[0].annee)} cy={y(m[0].pct)} r="3" fill={c.couleur} />
        )))}
        {avecPrev && cotes.map((c, i) => {
          const p = prevs[i]
          if (!p) return null
          const xp = x(anneePrevision) + (i === 0 ? -5 : 5)
          return (
            <g key={'prev' + c.cle}>
              {p.bas != null && (
                <g stroke={c.couleur} strokeWidth="2" strokeLinecap="round">
                  <line x1={xp} x2={xp} y1={y(p.haut)} y2={y(p.bas)} />
                  <line x1={xp - 4} x2={xp + 4} y1={y(p.haut)} y2={y(p.haut)} />
                  <line x1={xp - 4} x2={xp + 4} y1={y(p.bas)} y2={y(p.bas)} />
                </g>
              )}
              <circle cx={xp} cy={y(p.pct)} r="5.5" fill={c.couleur} stroke="#fff" strokeWidth="2" />
            </g>
          )
        })}
        {cotes.map((c, i) => etiquettes[i] && (
          <text key={'etq' + c.cle} x={etiquettes[i].x} y={etiquettes[i].y + 4} className="etiq-serie">{c.nom}</text>
        ))}
      </svg>
      {bulle && (
        <div className="bulle-graphe" style={{ left: `${Math.min(85, Math.max(15, (x(survol) / L) * 100))}%` }}>
          <b>{avecPrev && survol === anneePrevision ? `Prévision ${campagne}` : `Campagne ${campagneDe(survol)}`}</b>
          {bulle.map(({ c, texte }) => (
            <span key={c.cle} className="bulle-ligne"><i style={{ background: c.couleur }} />{c.nom} : {texte}</span>
          ))}
        </div>
      )}
      <div className="legende-graphe">
        {cotes.map((c) => <span key={c.cle}><i className="trait" style={{ background: c.couleur }} />{c.nom}</span>)}
        <span><i className="tirets" />100 = moyenne de la culture dans le gouvernorat</span>
        {avecPrev && <span><i className="point" style={{ background: '#5E6A5C' }} />Prévision {campagne} et intervalle 80 %</span>}
      </div>
      <details className="cmp-tableau">
        <summary>Voir les valeurs</summary>
        <TableauValeurs cotes={cotes} />
      </details>
    </div>
  )
}

function TableauValeurs({ cotes }) {
  const annees = [...new Set(cotes.flatMap((c) => c.serie.points.map((p) => p.annee)))].sort((a, b) => b - a)
  return (
    <table className="tableau">
      <thead>
        <tr>
          <th>Campagne</th>
          {cotes.map((c) => <th key={c.cle} className="num">{c.nom} ({c.serie.unite})</th>)}
        </tr>
      </thead>
      <tbody>
        {annees.map((a) => (
          <tr key={a}>
            <td>{campagneDe(a)}</td>
            {cotes.map((c) => {
              const p = c.serie.points.find((q) => q.annee === a)
              return <td key={c.cle} className="num">{p ? fmt(p.valeur) : '—'}{p?.pct != null && <small> · {fmt(p.pct, 0)} %</small>}</td>
            })}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
