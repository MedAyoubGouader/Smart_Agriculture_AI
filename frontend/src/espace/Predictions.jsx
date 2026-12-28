import { useEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { erreursDeChamps } from '../api/client.js'
import {
  MESSAGE_HISTORIQUE, chargerCatalogue, codesCultures, culture as infosCulture, pret, sansModele, useDonnees,
} from '../carte/donnees.js'
import {
  chargerEstimationsPassees, chargerFormulaire, chargerHistorique, lancerEstimation, useEstimationsPossibles, useExploitations, useReferentiels,
} from './donnees.js'
import { fmt, fmtHa, fmtProduction } from './format.js'
import { Icone } from './icones.jsx'
import { CLASSES, NIVEAUX, libellePrevision } from './predictions.js'
import { traceCulture } from './traces.js'

// Classe renvoyée par l'API → couleurs de l'espace connecté.
const CLE_CLASSE = { favorable: 'good', intermediaire: 'mid', faible: 'low', non_fiable: 'na' }
const lireNombre = (texte) => parseFloat(String(texte).replace(/\s/g, '').replace(',', '.'))
// Valeur d'une variable du modèle avec son unité (« part » = 0 à 1, affichée en %).
function valeurEntree(v, unite) {
  if (v == null) return 'non disponible'
  if (typeof v !== 'number') return v
  if (unite === 'part') return `${fmt(v * 100, 0)} %`
  const chiffres = Math.abs(v) >= 100 || Number.isInteger(v) ? 0 : Math.abs(v) >= 10 ? 1 : 2
  return `${fmt(v, chiffres)}${unite ? ` ${unite}` : ''}`
}
const ETAPES = ['Culture et lieu', 'Votre situation', 'Résultat']

/*
 * « Prédictions » (maquette App, écran predict) : l'agriculteur choisit une exploitation ou une région + culture,
 * répond à quelques questions propres au modèle (irrigation, saison, nombre d'arbres…), puis le serveur
 * interroge le modèle (POST /api/prediction/estimation/). Les questions viennent du serveur : rien n'est
 * propre à une culture ici.
 */
export default function Predictions() {
  const location = useLocation()
  const { referentiels } = useReferentiels()
  const { donnees: possibles, erreur: erreurPossibles } = useEstimationsPossibles()
  const { donnees: fermes } = useExploitations(0)

  const [etape, setEtape] = useState(1)
  const [mode, setMode] = useState(location.state?.exploitation ? 'ferme' : null)
  const [ferme, setFerme] = useState(location.state?.exploitation ?? null)
  const [region, setRegion] = useState({ gouvernorat: '', culture: '', superficie: '' })
  const [formulaire, setFormulaire] = useState(null)
  const [reponses, setReponses] = useState({})
  const [resultat, setResultat] = useState(null)
  const [envoi, setEnvoi] = useState(false)
  const [erreurs, setErreurs] = useState({})

  useDonnees()
  useEffect(() => { chargerCatalogue() }, [])
  const historiques = pret() ? codesCultures().filter(sansModele) : []

  const modeEffectif = mode ?? (fermes?.length ? 'ferme' : 'region')
  const parCulture = useMemo(
    () => new Map((possibles?.cultures ?? []).map((c) => [c.culture, new Set(c.gouvernorats)])),
    [possibles],
  )
  const possible = (culture, pcode) => Boolean(parCulture.get(culture)?.has(pcode))
  const cultures = referentiels?.cultures ?? []
  const nomCulture = (code) => cultures.find((c) => c.code === code)?.nom ?? code
  const nomGouv = (pcode) => referentiels?.gouvernorats.find((g) => g.pcode === pcode)?.nom ?? pcode

  // Cas choisi à l'étape 1 (exploitation ou région + culture).
  const exploitation = fermes?.find((f) => f.id === ferme)
  const cas = modeEffectif === 'ferme'
    ? exploitation && { culture: exploitation.culture, gouvernorat: exploitation.gouvernorat, superficie: exploitation.superficie_ha, nom: exploitation.nom }
    : region.culture && region.gouvernorat && {
      culture: region.culture, gouvernorat: region.gouvernorat,
      superficie: region.superficie.trim() ? lireNombre(region.superficie) : null,
    }

  async function continuer() {
    if (!cas) {
      setErreurs({ general: modeEffectif === 'ferme' ? 'Choisissez une exploitation.' : 'Choisissez un gouvernorat et une culture.' })
      return
    }
    if (cas.superficie != null && !(cas.superficie > 0)) {
      setErreurs({ superficie: 'Superficie en hectares, supérieure à 0 (ou laissez vide).' })
      return
    }
    setEnvoi(true)
    setErreurs({})
    try {
      const { data } = await chargerFormulaire(cas.culture, cas.gouvernorat)
      setFormulaire(data)
      setReponses(Object.fromEntries(data.champs.map((c) => [c.nom, c.defaut ?? ''])))
      setEtape(2)
    } catch (erreur) {
      setErreurs(erreursDeChamps(erreur))
    } finally {
      setEnvoi(false)
    }
  }

  async function lancer() {
    setEnvoi(true)
    setErreurs({})
    try {
      const { data } = await lancerEstimation({
        culture: cas.culture, gouvernorat: cas.gouvernorat, superficie_ha: cas.superficie ?? null, reponses,
      })
      if (!data.disponible) {
        setErreurs({ general: data.motif })
      } else {
        setResultat({ ...data, nom: cas.nom })
        setEtape(3)
      }
    } catch (erreur) {
      setErreurs(erreursDeChamps(erreur))
    } finally {
      setEnvoi(false)
    }
  }

  const allerA = (n) => n < etape && !envoi && (setErreurs({}), setEtape(n))

  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">Prédictions · campagne {libellePrevision(possibles?.campagne)}</div>
          <h1>Nouvelle prédiction</h1>
        </div>
        <ol className="etapes-pred">
          {ETAPES.map((libelle, i) => (
            <li key={libelle} className={i + 1 === etape ? 'en-cours' : i + 1 < etape ? 'faite' : ''}>
              <button type="button" onClick={() => allerA(i + 1)} disabled={i + 1 >= etape}>
                <span>{i + 1 < etape ? <Icone nom="coche" taille={14} epaisseur={2} /> : i + 1}</span>{libelle}
              </button>
            </li>
          ))}
        </ol>
      </div>

      {erreurPossibles && <p className="bandeau-err">Serveur injoignable : les modèles n'ont pas pu être chargés.</p>}

      {etape === 1 && (
        <section className="carte-ap etape-pred">
          <div className="etape-corps">
            <h2>Que voulez-vous prédire ?</h2>
            <div className="bascule" role="tablist">
              {[['ferme', 'Une de mes exploitations'], ['region', 'Une région et une culture']].map(([m, libelle]) => (
                <button key={m} type="button" role="tab" aria-selected={modeEffectif === m} className={modeEffectif === m ? 'on' : ''} onClick={() => { setMode(m); setErreurs({}) }}>
                  {libelle}
                </button>
              ))}
            </div>

            {modeEffectif === 'ferme' && (
              <div className="choix-fermes">
                {fermes == null && <p className="sec-vide nu">Chargement…</p>}
                {fermes?.length === 0 && <p className="sec-vide nu">Aucune exploitation enregistrée : choisissez « Une région et une culture ».</p>}
                {fermes?.map((f) => {
                  const ok = possible(f.culture, f.gouvernorat)
                  const historique = sansModele(f.culture)
                  return (
                    <button
                      key={f.id} type="button" role="radio" aria-checked={ferme === f.id} disabled={!ok}
                      className={'choix-ferme' + (ferme === f.id ? ' on' : '')} onClick={() => { setFerme(f.id); setErreurs({}) }}
                      title={ok ? '' : historique ? MESSAGE_HISTORIQUE : 'Pas de modèle pour cette culture dans ce gouvernorat'}
                    >
                      <span className="vignette"><Icone d={traceCulture(f.culture, f.categorie)} taille={24} epaisseur={1.35} /></span>
                      <span className="flex coupe">
                        <b>{f.nom}</b>
                        <small>{f.culture_nom} · {f.gouvernorat_nom} · {fmtHa(f.superficie_ha)} ha</small>
                        {!ok && <small className="hors">{historique ? MESSAGE_HISTORIQUE : 'Pas de modèle ici'}</small>}
                      </span>
                      <span className="radio" />
                    </button>
                  )
                })}
              </div>
            )}

            {modeEffectif === 'region' && (
              <div className="choix-region">
                <div className="deux-col etroit">
                  <label className="champ">
                    <span>Gouvernorat</span>
                    <select className="saisie" value={region.gouvernorat} onChange={(e) => { setRegion((r) => ({ ...r, gouvernorat: e.target.value })); setErreurs({}) }}>
                      <option value="">Choisir…</option>
                      {referentiels?.gouvernorats.map((g) => <option key={g.pcode} value={g.pcode}>{g.nom}</option>)}
                    </select>
                  </label>
                  <label className="champ">
                    <span>Superficie <em>· facultatif</em></span>
                    <span className={'saisie unite' + (erreurs.superficie ? ' err' : '')}>
                      <input value={region.superficie} onChange={(e) => { setRegion((r) => ({ ...r, superficie: e.target.value })); setErreurs({}) }} inputMode="decimal" placeholder="Rendement seul" />
                      <span>ha</span>
                    </span>
                    {erreurs.superficie && <span className="msg-err">{erreurs.superficie}</span>}
                  </label>
                </div>
                <div className="champ">
                  <span>Culture</span>
                  <div className="tuiles larges" role="radiogroup" aria-label="Culture">
                    {(possibles?.cultures ?? []).map(({ culture: code }) => {
                      const c = cultures.find((x) => x.code === code)
                      const horsZone = region.gouvernorat && !possible(code, region.gouvernorat)
                      return (
                        <button
                          key={code} type="button" role="radio" aria-checked={region.culture === code} disabled={Boolean(horsZone)}
                          className={'tuile' + (region.culture === code ? ' on' : '') + (horsZone ? ' hors' : '')}
                          onClick={() => { setRegion((r) => ({ ...r, culture: code })); setErreurs({}) }}
                          title={horsZone ? 'Pas de modèle pour cette culture dans ce gouvernorat' : ''}
                        >
                          <Icone d={traceCulture(code, c?.categorie)} taille={24} epaisseur={1.4} />
                          <span>{c?.nom ?? code}</span>
                          <small>{horsZone ? 'Pas de modèle ici' : c?.niveau === 'regional' ? 'Régionale' : 'Indicative'}</small>
                        </button>
                      )
                    })}
                    {/* Cultures de niveau « historique » : grisées, jamais estimées. */}
                    {historiques.map((code) => {
                      const c = infosCulture(code)
                      return (
                        <button key={code} type="button" disabled className="tuile hors" title={MESSAGE_HISTORIQUE} aria-label={`${c.nom} : ${MESSAGE_HISTORIQUE}`}>
                          <Icone d={traceCulture(code, c.categorie)} taille={24} epaisseur={1.4} />
                          <span>{c.nom}</span>
                          <small>Historique seulement</small>
                        </button>
                      )
                    })}
                  </div>
                  <p className="aide-champ">
                    Seules les cultures qui ont un modèle peuvent être estimées.
                    {historiques.length > 0 && <> Cultures grisées « Historique seulement » : {MESSAGE_HISTORIQUE.charAt(0).toLowerCase() + MESSAGE_HISTORIQUE.slice(1)}</>}
                  </p>
                </div>
              </div>
            )}
            {erreurs.general && <p className="bandeau-err">{erreurs.general}</p>}
          </div>
          <div className="etape-pied">
            <span className="flex" />
            <button type="button" className="btn-or grand" onClick={continuer} disabled={envoi}>
              {envoi && <span className="rouet" />}Continuer<Icone d="M5 12h14M13 6l6 6-6 6" taille={17} epaisseur={1.8} />
            </button>
          </div>
        </section>
      )}

      {etape === 2 && formulaire && (
        <section className="carte-ap etape-pred">
          <div className="etape-corps">
            <h2>Votre situation</h2>
            <p className="resume-cas">
              {nomCulture(cas.culture)} · {nomGouv(cas.gouvernorat)}
              {cas.superficie ? ` · ${fmtHa(cas.superficie)} ha` : ' · sans superficie (rendement seul)'}
              {cas.nom ? ` · « ${cas.nom} »` : ''}
            </p>
            {!formulaire.disponible ? (
              <div className="sec-vide nu avec-icone indispo">
                <span className="vignette ambre"><Icone nom="info" taille={20} /></span>
                <p><b>Prévision non disponible</b>{formulaire.motif}</p>
              </div>
            ) : (
              <>
                {formulaire.champs.length === 0 && <p className="aide-champ">Aucune question pour ce modèle : lancez directement la prédiction.</p>}
                {formulaire.champs.map((champ) => (
                  <Question
                    key={champ.nom} champ={champ} valeur={reponses[champ.nom] ?? ''} erreur={erreurs[champ.nom]}
                    onChange={(v) => { setReponses((r) => ({ ...r, [champ.nom]: v })); setErreurs({}) }}
                  />
                ))}
                <ul className="sources-pred">
                  <li><Icone nom="coche" taille={16} epaisseur={1.6} />{formulaire.methode}</li>
                  <li><Icone nom="coche" taille={16} epaisseur={1.6} />Statistiques agricoles officielles (DGEDA, CRDA)</li>
                  <li><Icone nom="coche" taille={16} epaisseur={1.6} />Climat récent du gouvernorat (CHIRPS, NASA POWER)</li>
                </ul>
              </>
            )}
            {erreurs.general && <p className="bandeau-err">{erreurs.general}</p>}
          </div>
          <div className="etape-pied">
            <button type="button" className="btn-sec grand" onClick={() => allerA(1)}>Retour</button>
            <span className="flex" />
            {formulaire.disponible && (
              <button type="button" className="btn-or grand" onClick={lancer} disabled={envoi}>
                {envoi && <span className="rouet" />}{envoi ? 'Calcul de la prédiction…' : 'Lancer la prédiction'}
              </button>
            )}
          </div>
        </section>
      )}

      {etape === 3 && resultat && (
        <Resultat r={resultat} onModifier={() => allerA(2)} onNouvelle={() => { setResultat(null); setEtape(1) }} />
      )}
    </div>
  )
}

function Question({ champ, valeur, erreur, onChange }) {
  if (champ.type === 'nombre') {
    return (
      <label className="champ question">
        <span>{champ.libelle}{champ.facultatif && <em> · facultatif</em>}</span>
        <span className={'saisie unite' + (erreur ? ' err' : '')}>
          <input value={valeur} onChange={(e) => onChange(e.target.value)} inputMode="decimal" placeholder="—" />
          {champ.unite && <span>{champ.unite}</span>}
        </span>
        {erreur ? <span className="msg-err">{erreur}</span> : champ.aide && <span className="aide-champ">{champ.aide}</span>}
      </label>
    )
  }
  const options = champ.facultatif ? [...champ.options, { valeur: '', libelle: 'Je ne sais pas' }] : champ.options
  return (
    <div className="champ question" role="radiogroup" aria-label={champ.libelle}>
      <span>{champ.libelle}</span>
      <div className="segments">
        {options.map((o) => (
          <button key={o.valeur} type="button" role="radio" aria-checked={valeur === o.valeur} className={valeur === o.valeur ? 'on' : ''} onClick={() => onChange(o.valeur)}>
            {o.libelle}
          </button>
        ))}
      </div>
      {erreur ? <span className="msg-err">{erreur}</span> : champ.aide && <span className="aide-champ">{champ.aide}</span>}
    </div>
  )
}

function Resultat({ r, onModifier, onNouvelle }) {
  const K = CLASSES[CLE_CLASSE[r.classe] ?? 'na']
  const risque = r.proba_faible_rendement == null ? null : Math.round(r.proba_faible_rendement * 100)
  const indicatif = r.niveau === 'regional_indicatif'
  const [historique, setHistorique] = useState(null)
  useEffect(() => {
    let actif = true
    Promise.all([
      chargerHistorique(r.gouvernorat.pcode, r.culture.code).then(({ data }) => data.serie, () => []),
      chargerEstimationsPassees(r.gouvernorat.pcode, r.culture.code).then(({ data }) => data.valeurs, () => []),
    ]).then(([serie, estimations]) => actif && setHistorique({ serie, estimations }))
    return () => { actif = false }
  }, [r.gouvernorat.pcode, r.culture.code])
  const climat = r.entrees.filter((e) => e.normale != null)
  const autres = r.entrees.filter((e) => e.normale == null)
  const pct = (r.confiance * 100).toFixed(0)

  return (
    <div className="resultat-pred">
      <div className="page-tete">
        <div className="flex">
          <h2 className="titre-res">{r.culture.nom} · {r.gouvernorat.nom}{r.nom ? ` · ${r.nom}` : ''}</h2>
          <div className="sous-res">Campagne {r.campagne} · {r.contexte}{r.superficie_ha ? ` · ${fmtHa(r.superficie_ha)} ha` : ''}</div>
        </div>
        <button type="button" className="btn-sec" onClick={onModifier}>Modifier</button>
        <button type="button" className="btn-or" onClick={onNouvelle}><Icone nom="plus" taille={17} epaisseur={1.8} />Nouvelle prédiction</button>
      </div>

      <section className="hero-pred">
        <div>
          <div className="hero-etiq">Production estimée</div>
          {r.production_t != null ? (
            <>
              <div className="hero-val">{fmtProduction(r.production_t)}<small>t</small></div>
              <div className="hero-ic">Intervalle à {pct} % : [{fmtProduction(r.production_basse_t)} – {fmtProduction(r.production_haute_t)}] t</div>
              <div className="hero-note">Rendement prédit × {fmtHa(r.superficie_ha)} ha</div>
            </>
          ) : (
            <p className="hero-note grand">Indiquez une superficie à l'étape 1 pour estimer la production en tonnes.</p>
          )}
          {r.huile && (
            <div className="hero-huile">
              <span>Équivalent huile d'olive (~{fmt(r.huile.taux_pct, 0)} % des olives)</span>
              {r.huile.tonnes != null ? (
                <b>{fmtProduction(r.huile.tonnes)} t · {fmt(r.huile.litres, 0)} L</b>
              ) : (
                <b>{fmt(r.huile.t_ha)} t/ha</b>
              )}
              {r.huile.tonnes_haute != null && (
                <small>[{fmtProduction(r.huile.tonnes_basse)} – {fmtProduction(r.huile.tonnes_haute)}] t</small>
              )}
            </div>
          )}
        </div>
        <div>
          <div className="hero-etiq">Rendement prédit</div>
          <div className="hero-val">{fmt(r.rendement_predit_t_ha)}<small>t/ha</small></div>
          {r.borne_basse_t_ha != null && <div className="hero-ic">Intervalle à {pct} % : [{fmt(r.borne_basse_t_ha)} – {fmt(r.borne_haute_t_ha)}] t/ha</div>}
          <div className="hero-badges">
            <span className="pastille-sombre" style={{ background: K.sombre, color: K.sombreFg }}>{K.libelle}</span>
            <span className="badge-niveau">{NIVEAUX[r.niveau] ?? r.niveau}{indicatif ? ' · estimation indicative' : ''}</span>
          </div>
          {r.ecart_moyenne_pct != null && (
            <div className="hero-note">{r.ecart_moyenne_pct > 0 ? '+' : ''}{fmt(r.ecart_moyenne_pct, 0)} % par rapport à la moyenne du gouvernorat ({fmt(r.moyenne_historique_t_ha)} t/ha)</div>
          )}
        </div>
        <div>
          <div className="hero-risque-tete">
            <span className="hero-etiq">Risque de faible rendement</span>
            <b>{risque == null ? '—' : `${risque} %`}</b>
          </div>
          <div className="jauge">
            <span /><span /><span />
            {risque != null && <i style={{ left: `${Math.min(100, Math.max(0, risque))}%` }} />}
          </div>
          <div className="jauge-axe"><span>0</span><span>25</span><span>50</span><span>75</span><span>100 %</span></div>
          <div className="hero-note">
            {risque == null
              ? 'Pas de moyenne historique : risque non calculé.'
              : `Probabilité que le rendement soit inférieur à 80 % de la moyenne du gouvernorat (${fmt(r.moyenne_historique_t_ha * 0.8)} t/ha).`}
          </div>
        </div>
      </section>

      <div className="grille-2">
        <section className="carte-ap pad">
          <div className="sec-tete nu">
            <h2>Historique {r.gouvernorat.nom} · {r.culture.nom}</h2>
            <span className="sec-legende">t/ha</span>
          </div>
          {historique == null ? <p className="aide-champ">Chargement de l'historique…</p> : (
            <GraphiqueHistorique serie={historique.serie} estimations={historique.estimations} moyenne={r.moyenne_historique_t_ha} r={r} couleur={K.point} />
          )}
        </section>

        <section className="carte-ap pad">
          <div className="sec-tete nu"><h2>Données utilisées par le modèle</h2></div>
          {climat.length > 0 && <p className="aide-champ">Climat de la campagne comparé à la normale 1991-2020</p>}
          <div className="facteurs">
            {climat.map((e) => <Facteur key={e.nom} e={e} />)}
          </div>
          {autres.length > 0 && (
            <dl className="autres-entrees">
              {autres.map((e) => (
                <div key={e.nom}>
                  <dt>{e.libelle}</dt>
                  <dd>{valeurEntree(e.valeur, e.unite)}</dd>
                </div>
              ))}
            </dl>
          )}
        </section>
      </div>

      {(r.hypotheses.length > 0 || r.prevision_carte_t_ha != null) && (
        <section className="carte-ap sec-vide avec-icone grand">
          <span className="vignette"><Icone nom="info" taille={20} epaisseur={1.4} /></span>
          <div className="flex">
            <b>À savoir sur cette estimation</b>
            <ul className="liste-aide">
              {r.hypotheses.map((h) => <li key={h}>{h}</li>)}
              {r.prevision_carte_t_ha != null && (
                <li>Prévision de la carte pour l'ensemble du gouvernorat : {fmt(r.prevision_carte_t_ha)} t/ha (tous cas confondus).</li>
              )}
            </ul>
          </div>
        </section>
      )}

      <p className="sec-note nu">
        Estimation issue d'un modèle statistique, non une garantie. Modèle {r.version_modele}
        {r.mae != null && ` · erreur moyenne sur les années de test : ${fmt(r.mae)} t/ha`}.
        Sources : statistiques agricoles officielles (DGEDA, CRDA), climat CHIRPS et NASA POWER.
      </p>
    </div>
  )
}

function Facteur({ e }) {
  const manque = e.valeur == null
  const echelle = Math.max(e.valeur ?? 0, e.normale) * 1.25 || 1
  // Écart en % seulement pour les cumuls de pluie ; ailleurs on compare les deux valeurs.
  const ecart = manque || !e.normale || e.unite !== 'mm' ? null : ((e.valeur - e.normale) / e.normale) * 100
  return (
    <div className={'facteur' + (manque ? ' manque' : '')}>
      <div className="facteur-tete">
        <b>{e.libelle}</b>
        {e.periode && <small>{e.periode}</small>}
        <span>{manque ? 'pas encore publiée' : valeurEntree(e.valeur, e.unite)}</span>
      </div>
      {!manque && (
        <div className="facteur-piste">
          <span style={{ width: `${(e.valeur / echelle) * 100}%` }} />
          <i style={{ left: `${(e.normale / echelle) * 100}%` }} title="Normale 1991-2020" />
        </div>
      )}
      <div className="facteur-pied">
        Normale {valeurEntree(e.normale, e.unite)}
        {ecart != null && <b> · {ecart > 0 ? '+' : ''}{fmt(ecart, 0)} %</b>}
        {manque && ' · le modèle utilise la valeur habituelle'}
      </div>
    </div>
  )
}

// Pas « rond » pour les graduations : 1, 2, 2,5 ou 5 × 10^k.
function pasRond(brut) {
  const p = 10 ** Math.floor(Math.log10(brut))
  return [1, 2, 2.5, 5, 10].map((m) => m * p).find((m) => m >= brut)
}

const L = 640, H = 236, G = 44, D = 624, HAUT = 14, BAS = 200

function GraphiqueHistorique({ serie, estimations = [], moyenne, r, couleur }) {
  const [survol, setSurvol] = useState(null)
  const zone = useRef(null)
  const points = serie.filter((s) => s.rendement_t_ha != null).map((s) => ({ annee: s.annee, v: s.rendement_t_ha }))
  // Campagnes passées sans chiffre officiel : estimation du modèle, dessinée à part (cercles vides, pointillés).
  const estimes = estimations.map(([, a, v, bb, bh]) => ({ annee: a, v, bb, bh, estime: true }))
  const tous = [...points, ...estimes].sort((p, q) => p.annee - q.annee)
  const annee = Number(r.campagne.split('-')[1])
  if (!points.length) return <p className="aide-champ">Pas d'historique officiel pour ce gouvernorat.</p>

  const a0 = points[0].annee
  const max = Math.max(...tous.map((p) => p.bh ?? p.v), r.borne_haute_t_ha ?? r.rendement_predit_t_ha, (moyenne ?? 0) * 1.1)
  const pas = pasRond(max / 4)
  const yMax = Math.ceil(max / pas) * pas
  const x = (a) => G + ((a - a0) / (annee - a0)) * (D - G)
  const y = (v) => BAS - (v / yMax) * (BAS - HAUT)
  const graduations = Array.from({ length: Math.round(yMax / pas) + 1 }, (_, i) => i * pas)
  // Une ligne par suite d'années consécutives (pas de trait à travers les années manquantes).
  const morceaux = points.reduce((acc, p, i) => {
    if (i === 0 || p.annee - points[i - 1].annee > 1) acc.push([])
    acc[acc.length - 1].push(p)
    return acc
  }, [])
  const pointilles = tous.slice(1).map((p, i) => [tous[i], p])
    .filter(([p, q]) => (p.estime || q.estime) && q.annee - p.annee === 1)
  const dernier = tous[tous.length - 1]
  const reperes = [a0, Math.round((a0 + annee) / 2), annee]

  function bouger(evt) {
    const boite = zone.current.getBoundingClientRect()
    const xs = ((evt.clientX - boite.left) / boite.width) * L
    const cibles = [...tous, { annee, v: r.rendement_predit_t_ha, prev: true }]
    setSurvol(cibles.reduce((m, p) => (Math.abs(x(p.annee) - xs) < Math.abs(x(m.annee) - xs) ? p : m)))
  }

  return (
    <div className="graphe-pred">
      <svg ref={zone} viewBox={`0 0 ${L} ${H}`} onMouseMove={bouger} onMouseLeave={() => setSurvol(null)} role="img"
        aria-label={`Rendements observés de ${a0} à ${points.at(-1).annee}${estimes.length ? ', estimations du modèle' : ''} et prédiction ${r.campagne}`}>
        {graduations.map((g) => (
          <g key={g}>
            <line x1={G} x2={D} y1={y(g)} y2={y(g)} stroke="#EFECE4" />
            <text x={G - 8} y={y(g) + 4} textAnchor="end" className="axe">{fmt(g, pas < 1 ? 1 : 0)}</text>
          </g>
        ))}
        {reperes.map((a) => <text key={a} x={x(a)} y={H - 12} textAnchor="middle" className="axe">{a}</text>)}
        {moyenne != null && (
          <>
            <line x1={G} x2={D} y1={y(moyenne)} y2={y(moyenne)} stroke="#7A8577" strokeDasharray="5 4" />
            <line x1={G} x2={D} y1={y(moyenne * 1.1)} y2={y(moyenne * 1.1)} stroke="#B9B39F" strokeDasharray="2 4" />
            <line x1={G} x2={D} y1={y(moyenne * 0.9)} y2={y(moyenne * 0.9)} stroke="#B9B39F" strokeDasharray="2 4" />
          </>
        )}
        {morceaux.map((m) => (
          m.length > 1
            ? <polyline key={m[0].annee} points={m.map((p) => `${x(p.annee)},${y(p.v)}`).join(' ')} fill="none" stroke="#17211B" strokeWidth="2" strokeLinejoin="round" />
            : <circle key={m[0].annee} cx={x(m[0].annee)} cy={y(m[0].v)} r="2.5" fill="#17211B" />
        ))}
        {pointilles.map(([p, q]) => (
          <line key={p.annee} x1={x(p.annee)} y1={y(p.v)} x2={x(q.annee)} y2={y(q.v)} stroke="#17211B" strokeWidth="1.6" strokeDasharray="2 3" strokeOpacity=".7" />
        ))}
        {estimes.map((p) => (
          <g key={p.annee}>
            {p.bb != null && <line x1={x(p.annee)} x2={x(p.annee)} y1={y(p.bh)} y2={y(p.bb)} stroke="#17211B" strokeOpacity=".18" strokeWidth="2" />}
            <circle cx={x(p.annee)} cy={y(p.v)} r="3.5" fill="#fff" stroke="#17211B" strokeWidth="1.6" />
          </g>
        ))}
        <line x1={x(dernier.annee)} y1={y(dernier.v)} x2={x(annee)} y2={y(r.rendement_predit_t_ha)} stroke={couleur} strokeWidth="1.6" strokeDasharray="3 3" />
        {r.borne_basse_t_ha != null && (
          <g stroke={couleur} strokeWidth="2.5" strokeLinecap="round">
            <line x1={x(annee)} x2={x(annee)} y1={y(r.borne_haute_t_ha)} y2={y(r.borne_basse_t_ha)} />
            <line x1={x(annee) - 6} x2={x(annee) + 6} y1={y(r.borne_haute_t_ha)} y2={y(r.borne_haute_t_ha)} />
            <line x1={x(annee) - 6} x2={x(annee) + 6} y1={y(r.borne_basse_t_ha)} y2={y(r.borne_basse_t_ha)} />
          </g>
        )}
        <circle cx={x(annee)} cy={y(r.rendement_predit_t_ha)} r="6.5" fill={couleur} stroke="#fff" strokeWidth="2.5" />
        <text x={x(annee) - 12} y={y(r.rendement_predit_t_ha) - 10} textAnchor="end" className="etiq-pred">
          Prévision {fmt(r.rendement_predit_t_ha)}
        </text>
        {survol && (
          <line x1={x(survol.annee)} x2={x(survol.annee)} y1={HAUT} y2={BAS} stroke="#17211B" strokeOpacity=".25" />
        )}
      </svg>
      {survol && (
        <div className="bulle-graphe" style={{ left: `${(x(survol.annee) / L) * 100}%` }}>
          <b>{survol.prev ? `Prévision ${r.campagne}` : `${survol.annee - 1}-${survol.annee}`}</b>
          {fmt(survol.v)} t/ha{survol.prev ? '' : survol.estime ? ' · estimation du modèle, pas un chiffre officiel' : ' observé'}
        </div>
      )}
      <div className="legende-graphe">
        <span><i className="trait" />Observé (statistiques officielles)</span>
        {estimes.length > 0 && <span><i className="rond-vide" />Estimation du modèle (pas de chiffre officiel publié)</span>}
        <span><i className="point" style={{ background: couleur }} />Prévision et intervalle {(r.confiance * 100).toFixed(0)} %</span>
        {moyenne != null && <span><i className="tirets" />Moyenne du gouvernorat</span>}
        {moyenne != null && <span><i className="pointilles" />Seuils de classe (±10 %)</span>}
      </div>
    </div>
  )
}
