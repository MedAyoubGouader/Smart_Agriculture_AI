import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useOutletContext } from 'react-router-dom'
import { useAuth } from '../auth/useAuth.js'
import { useExploitations } from './donnees.js'
import { fmt, fmtHa, pluriel, semaineEnCours } from './format.js'
import { Icone } from './icones.jsx'
import {
  MODE_DEMO, PERIODES, PRIORITES, TYPES, aujourdhuiIso, contexteAssistant, genererPlan, periode, usePlanning,
} from './planning.js'
import { CLASSES } from './predictions.js'
import { traceCulture } from './traces.js'

const CLE_CLASSE = { favorable: 'good', intermediaire: 'mid', faible: 'low', non_fiable: 'na' }
const dateCourte = (d) => new Date(d + 'T12:00:00').toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' })
const dateLongue = (d) => new Date(d + 'T12:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })

/*
 * « Planning » : tâches à faire pour chaque exploitation (semis, fertilisation, irrigation, traitement, récolte…).
 * Un assistant reçoit la situation de l'exploitation (culture, lieu, surface, prévision, irrigation, remarques,
 * tâches déjà faites) et propose un plan, que l'agriculteur relit avant de l'ajouter. Tout est modifiable et cochable.
 * Données : planning.js (aujourd'hui dans le navigateur, demain l'API).
 */
export default function Planning() {
  const { utilisateur } = useAuth()
  const { notifier } = useOutletContext()
  const location = useLocation()
  const { donnees: fermes, erreur } = useExploitations(0)
  const planning = usePlanning(utilisateur.id)
  const taches = planning.taches

  const [filtre, setFiltre] = useState('toutes')
  const [voirFaites, setVoirFaites] = useState(false)
  const [generation, setGeneration] = useState(location.state?.generer ?? null) // id d'exploitation ou '' (à choisir)
  const [edition, setEdition] = useState(null) // null | {} (nouvelle) | tâche

  const parId = new Map((fermes ?? []).map((f) => [f.id, f]))
  const visibles = (taches ?? [])
    .filter((t) => parId.has(t.exploitation) || t.exploitation == null)
    .filter((t) => filtre === 'toutes' || t.exploitation === filtre)
    .sort((a, b) => a.date.localeCompare(b.date))
  const groupes = Object.keys(PERIODES).map((p) => [p, visibles.filter((t) => periode(t) === p)])
  const compte = (p) => groupes.find(([g]) => g === p)[1].length
  const sansPlan = (fermes ?? []).filter((f) => !(taches ?? []).some((t) => t.exploitation === f.id))
  const chargement = fermes == null || taches == null

  async function ajouter(exploitation, liste, remplacer) {
    try {
      await planning.ajouterPlan(exploitation, liste, remplacer)
    } catch {
      return notifier("Le plan n'a pas pu être enregistré. Réessayez.")
    }
    setGeneration(null)
    setFiltre(exploitation)
    notifier(`${pluriel(liste.length, 'tâche')} ajoutée${liste.length > 1 ? 's' : ''} au planning`)
  }

  // Enregistrer / supprimer : le panneau ne se ferme que si le serveur a accepté.
  async function agir(action, message) {
    try {
      await action()
    } catch {
      return notifier("L'opération n'a pas pu être enregistrée. Réessayez.")
    }
    setEdition(null)
    notifier(message)
  }
  const basculer = (t) => planning.basculer(t).catch(() => notifier("La tâche n'a pas pu être mise à jour."))

  return (
    <div className="page">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">Planning · {semaineEnCours()}</div>
          <h1>Planning des tâches</h1>
        </div>
        <button type="button" className="btn-sec" onClick={() => setEdition({})} disabled={!fermes?.length}>
          <Icone nom="plus" taille={18} epaisseur={1.8} />Ajouter une tâche
        </button>
        <button type="button" className="btn-or" onClick={() => setGeneration(filtre === 'toutes' ? '' : filtre)} disabled={!fermes?.length}>
          <Icone d={ETINCELLE} taille={18} epaisseur={1.6} />Générer un plan avec l'assistant
        </button>
      </div>

      {(erreur || planning.erreur) && <p className="bandeau-err">Serveur injoignable : le planning n'a pas pu être chargé.</p>}
      {MODE_DEMO && (
        <p className="bandeau-demo">
          <Icone nom="info" taille={16} />
          <span>
            <b>Assistant en démonstration.</b> Les plans proposés viennent d'un calendrier type ; vos tâches sont bien
            enregistrées sur votre compte. L'assistant IA (interrogé par le serveur) arrive à l'étape suivante.
          </span>
        </p>
      )}

      <div className="kpis trois">
        <Kpi icone="alerte" titre="En retard" valeur={chargement ? '—' : compte('retard')} sous="à faire ou à décaler" />
        <Kpi icone="calendrier" titre="Cette semaine" valeur={chargement ? '—' : compte('semaine')} sous="dans les 7 prochains jours" />
        <Kpi icone="coche" titre="Faites" valeur={chargement ? '—' : compte('faite')} sous={chargement ? ' ' : `sur ${visibles.length} tâche${visibles.length > 1 ? 's' : ''}`} />
      </div>

      {!chargement && fermes.length === 0 && (
        <section className="carte-ap sec-vide avec-icone grand">
          <span className="vignette"><Icone nom="ferme" taille={22} epaisseur={1.4} /></span>
          <p>
            <b>Ajoutez d'abord une exploitation</b>
            Le planning se construit pour chaque exploitation : culture, gouvernorat et superficie servent à proposer les tâches.
            <Link to="/espace/exploitations" className="lien-ap"> Mes exploitations</Link>
          </p>
        </section>
      )}

      {sansPlan.length > 0 && (
        <section className="carte-ap sans-plan">
          {sansPlan.map((f) => (
            <div key={f.id} className="sans-plan-ligne">
              <span className="vignette petite"><Icone d={traceCulture(f.culture, f.categorie)} taille={18} epaisseur={1.4} /></span>
              <span className="flex coupe">
                <b>{f.nom} n'a pas encore de plan</b>
                <small>{f.culture_nom} · {f.gouvernorat_nom} · {fmtHa(f.superficie_ha)} ha</small>
              </span>
              <button type="button" className="btn-or petit" onClick={() => setGeneration(f.id)}>
                <Icone d={ETINCELLE} taille={16} epaisseur={1.6} />Générer son plan
              </button>
            </div>
          ))}
        </section>
      )}

      {fermes?.length > 0 && (
        <div className="filtres-plan">
          <div className="puces-filtre" role="tablist" aria-label="Exploitation">
            <button type="button" role="tab" aria-selected={filtre === 'toutes'} className={filtre === 'toutes' ? 'on' : ''} onClick={() => setFiltre('toutes')}>
              Toutes
            </button>
            {fermes.map((f) => (
              <button key={f.id} type="button" role="tab" aria-selected={filtre === f.id} className={filtre === f.id ? 'on' : ''} onClick={() => setFiltre(f.id)}>
                <Icone d={traceCulture(f.culture, f.categorie)} taille={15} epaisseur={1.5} />{f.nom}
              </button>
            ))}
          </div>
          <label className="case">
            <input type="checkbox" checked={voirFaites} onChange={(e) => setVoirFaites(e.target.checked)} />
            Afficher les tâches faites
          </label>
        </div>
      )}

      {chargement && !erreur && <p className="sec-vide nu">Chargement…</p>}
      {!chargement && fermes.length > 0 && visibles.length === 0 && (
        <section className="carte-ap sec-vide avec-icone grand">
          <span className="vignette"><Icone nom="calendrier" taille={22} epaisseur={1.4} /></span>
          <p>
            <b>Aucune tâche{filtre !== 'toutes' ? ' pour cette exploitation' : ''}</b>
            Générez un plan avec l'assistant : il propose les étapes de la campagne selon votre culture et votre situation,
            et vous choisissez celles à garder.
          </p>
        </section>
      )}

      {groupes.filter(([p, liste]) => liste.length && (p !== 'faite' || voirFaites)).map(([p, liste]) => (
        <section key={p} className={'carte-ap groupe-taches ' + p}>
          <div className="sec-tete">
            <h2>{PERIODES[p]}</h2>
            <span className="compteur">{liste.length}</span>
          </div>
          {liste.map((t) => (
            <LigneTache
              key={t.id} t={t} ferme={parId.get(t.exploitation)} afficherFerme={filtre === 'toutes'}
              onBasculer={() => basculer(t)} onModifier={() => setEdition(t)}
            />
          ))}
        </section>
      ))}

      {visibles.length > 0 && (
        <p className="sec-note nu">
          Conseils indicatifs, à adapter à votre parcelle et à la météo réelle. En cas de doute, demandez l'avis du CRDA
          ou d'un conseiller agricole.
        </p>
      )}

      {generation != null && fermes && (
        <PanneauGeneration
          fermes={fermes} initiale={generation} taches={taches ?? []}
          onFermer={() => setGeneration(null)} onAjouter={ajouter}
        />
      )}
      {edition && (
        <PanneauTache
          tache={edition} fermes={fermes ?? []} filtre={filtre}
          onFermer={() => setEdition(null)}
          onEnregistrer={(t) => agir(() => planning.enregistrer(t), t.id ? 'Tâche modifiée' : 'Tâche ajoutée')}
          onSupprimer={(id) => agir(() => planning.supprimer(id), 'Tâche supprimée')}
        />
      )}
    </div>
  )
}

const ETINCELLE = 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z'

function Kpi({ icone, titre, valeur, sous }) {
  return (
    <div className="carte-ap kpi">
      <div className="kpi-titre"><Icone nom={icone} taille={17} />{titre}</div>
      <div className="kpi-val">{valeur}</div>
      <div className="kpi-sous">{sous}</div>
    </div>
  )
}

export function LigneTache({ t, ferme, afficherFerme, onBasculer, onModifier, compacte }) {
  const [ouverte, setOuverte] = useState(false)
  const type = TYPES[t.type] ?? TYPES.autre
  return (
    <div className={'tache' + (t.faite ? ' faite' : '') + (compacte ? ' compacte' : '')}>
      <button type="button" className="tache-case" role="checkbox" aria-checked={t.faite} onClick={onBasculer} title={t.faite ? 'Marquer à faire' : 'Marquer comme faite'}>
        {t.faite && <Icone nom="coche" taille={14} epaisseur={2.4} />}
      </button>
      <span className="vignette petite"><Icone d={type.d} taille={17} epaisseur={1.5} /></span>
      <div className="flex">
        <div className="tache-titre">
          <b>{t.titre}</b>
          {t.priorite === 'haute' && !t.faite && <span className="etiq-prio">{PRIORITES.haute}</span>}
        </div>
        <div className="tache-meta">
          <span>{dateCourte(t.date)}</span>
          <span>{type.libelle}</span>
          {afficherFerme && ferme && <span>{ferme.nom}</span>}
          {!compacte && <span className={'source ' + t.source}>{t.source === 'assistant' ? 'Proposée par l\'assistant' : 'Ajoutée par vous'}</span>}
        </div>
        {ouverte && t.explication && <p className="tache-pourquoi">{t.explication}</p>}
      </div>
      {!compacte && t.explication && (
        <button type="button" className="btn-mini" onClick={() => setOuverte((o) => !o)} aria-expanded={ouverte}>
          {ouverte ? 'Masquer' : 'Pourquoi ?'}
        </button>
      )}
      {onModifier && (
        <button type="button" className="btn-icone discret" onClick={onModifier} title="Modifier" aria-label={`Modifier « ${t.titre} »`}>
          <Icone nom="crayon" taille={16} />
        </button>
      )}
    </div>
  )
}

function useEchap(onFermer) {
  useEffect(() => {
    const echap = (e) => e.key === 'Escape' && onFermer()
    document.addEventListener('keydown', echap)
    return () => document.removeEventListener('keydown', echap)
  }, [onFermer])
}

function PanneauGeneration({ fermes, initiale, taches, onFermer, onAjouter }) {
  useEchap(onFermer)
  const [ferme, setFerme] = useState(initiale || fermes[0].id)
  const [reponses, setReponses] = useState({ irrigation: '', remarques: '' })
  const [etat, setEtat] = useState('question') // question | calcul | proposition | erreur
  const [proposition, setProposition] = useState([])
  const [retenues, setRetenues] = useState(new Set())
  const [remplacer, setRemplacer] = useState(true)
  const actif = useRef(true)
  useEffect(() => {
    actif.current = true // remis à vrai : en développement, React monte deux fois les composants (StrictMode)
    return () => { actif.current = false }
  }, [])

  const exploitation = fermes.find((f) => f.id === Number(ferme))
  const contexte = contexteAssistant(exploitation, reponses, taches)
  const anciennes = taches.filter((t) => t.exploitation === exploitation.id && t.source === 'assistant' && !t.faite).length
  const pr = exploitation.prediction
  const K = CLASSES[pr?.disponible ? CLE_CLASSE[pr.classe] ?? 'na' : 'na']

  async function generer() {
    setEtat('calcul')
    try {
      const liste = await genererPlan(contexte)
      if (!actif.current) return
      setProposition(liste)
      setRetenues(new Set(liste.map((_, i) => i)))
      setEtat('proposition')
    } catch {
      if (actif.current) setEtat('erreur')
    }
  }
  const basculer = (i) => setRetenues((r) => {
    const n = new Set(r)
    if (n.has(i)) n.delete(i)
    else n.add(i)
    return n
  })

  return (
    <div className="tiroir" role="dialog" aria-modal="true" aria-labelledby="titre-gen">
      <div className="tiroir-fond" onClick={onFermer} />
      <div className="tiroir-corps large">
        <div className="tiroir-tete">
          <div className="flex">
            <h2 id="titre-gen">Plan proposé par l'assistant</h2>
            <p>L'assistant tient compte de votre culture, de votre région et de la prévision de la campagne. Vous choisissez les tâches à garder.</p>
          </div>
          <button type="button" className="btn-icone discret" onClick={onFermer} aria-label="Fermer"><Icone nom="croix" taille={18} /></button>
        </div>

        <div className="tiroir-contenu">
          {etat !== 'proposition' && (
            <>
              <label className="champ">
                <span>Exploitation</span>
                <select className="saisie" value={ferme} onChange={(e) => setFerme(Number(e.target.value))} disabled={etat === 'calcul'}>
                  {fermes.map((f) => <option key={f.id} value={f.id}>{f.nom} · {f.culture_nom}</option>)}
                </select>
              </label>

              <div className="champ" role="radiogroup" aria-label="Votre champ est-il irrigué ?">
                <span>Votre champ est-il irrigué ?</span>
                <div className="segments">
                  {[['oui', 'Oui'], ['non', 'Non, en sec'], ['', 'Je ne sais pas']].map(([v, l]) => (
                    <button key={v} type="button" role="radio" aria-checked={reponses.irrigation === v} className={reponses.irrigation === v ? 'on' : ''} onClick={() => setReponses((r) => ({ ...r, irrigation: v }))}>
                      {l}
                    </button>
                  ))}
                </div>
              </div>

              <label className="champ">
                <span>Votre situation, vos objectifs <em>· facultatif</em></span>
                <textarea
                  className="saisie zone" rows={3} maxLength={500} value={reponses.remarques}
                  onChange={(e) => setReponses((r) => ({ ...r, remarques: e.target.value }))}
                  placeholder="Ex. : sol argileux, semis déjà fait le 20 novembre, peu de main-d'œuvre en mars…"
                />
                <span className="aide-champ">Ne mettez pas d'informations personnelles : ce texte est transmis à l'assistant.</span>
              </label>

              <div className="contexte-ia">
                <div className="contexte-tete"><Icone nom="info" taille={16} />Ce que l'assistant reçoit</div>
                <dl>
                  <div><dt>Culture</dt><dd>{contexte.culture} <small>({contexte.categorie_nom})</small></dd></div>
                  <div><dt>Lieu</dt><dd>{contexte.gouvernorat}{contexte.delegation ? ` · ${contexte.delegation}` : ''}</dd></div>
                  <div><dt>Superficie</dt><dd>{fmtHa(contexte.superficie_ha)} ha</dd></div>
                  <div><dt>Irrigation</dt><dd>{contexte.irrigation === 'oui' ? 'Irrigué' : contexte.irrigation === 'non' ? 'En sec' : 'Non précisé'}</dd></div>
                  <div>
                    <dt>Prévision {contexte.prevision?.campagne ?? ''}</dt>
                    <dd>
                      {contexte.prevision ? (
                        <>
                          {fmt(contexte.prevision.rendement_t_ha)} t/ha <small>[{fmt(contexte.prevision.intervalle_t_ha[0])} – {fmt(contexte.prevision.intervalle_t_ha[1])}]</small>
                          <span className="pastille mini" style={{ background: K.bg, color: K.fg }}>{K.libelle}</span>
                        </>
                      ) : 'Pas de prévision'}
                    </dd>
                  </div>
                  {contexte.prevision?.risque_faible_rendement != null && (
                    <div><dt>Risque de faible rendement</dt><dd>{fmt(contexte.prevision.risque_faible_rendement * 100, 0)} %</dd></div>
                  )}
                  <div><dt>Tâches déjà faites</dt><dd>{contexte.taches_deja_faites.length}</dd></div>
                  <div><dt>Date</dt><dd>{dateLongue(contexte.date)}</dd></div>
                </dl>
                <p>Le nom de l'exploitation, votre nom et votre email ne sont jamais transmis.</p>
              </div>
              {etat === 'erreur' && <p className="bandeau-err">L'assistant n'a pas pu répondre. Réessayez dans un instant.</p>}
            </>
          )}

          {etat === 'proposition' && (
            <>
              <p className="resume-cas">{exploitation.nom} · {exploitation.culture_nom} · {exploitation.gouvernorat_nom}</p>
              {proposition.length === 0 ? (
                <p className="sec-vide nu">Aucune tâche à proposer d'ici la fin de la campagne pour cette culture.</p>
              ) : (
                <div className="propositions">
                  {proposition.map((t, i) => {
                    const type = TYPES[t.type] ?? TYPES.autre
                    return (
                      <label key={i} className={'proposition' + (retenues.has(i) ? ' on' : '')}>
                        <input type="checkbox" checked={retenues.has(i)} onChange={() => basculer(i)} />
                        <span className="vignette petite"><Icone d={type.d} taille={16} epaisseur={1.5} /></span>
                        <span className="flex">
                          <b>{t.titre}</b>
                          <small>{dateCourte(t.date)} · {type.libelle}{t.priorite === 'haute' ? ' · prioritaire' : ''}</small>
                          <em>{t.explication}</em>
                        </span>
                      </label>
                    )
                  })}
                </div>
              )}
              {anciennes > 0 && (
                <label className="case">
                  <input type="checkbox" checked={remplacer} onChange={(e) => setRemplacer(e.target.checked)} />
                  Remplacer les {anciennes} tâche{anciennes > 1 ? 's' : ''} de l'assistant pas encore faite{anciennes > 1 ? 's' : ''} pour cette exploitation
                </label>
              )}
              <p className="aide-champ">Conseil indicatif : vérifiez les dates selon la météo et l'état de votre culture. Vous pourrez tout modifier ensuite.</p>
            </>
          )}
        </div>

        <div className="tiroir-pied">
          {etat === 'proposition' ? (
            <>
              <button type="button" className="btn-sec" onClick={() => setEtat('question')}>Retour</button>
              <span className="flex" />
              <button type="button" className="btn-or" disabled={!retenues.size} onClick={() => onAjouter(exploitation.id, proposition.filter((_, i) => retenues.has(i)), remplacer)}>
                Ajouter {pluriel(retenues.size, 'tâche')} au planning
              </button>
            </>
          ) : (
            <>
              <button type="button" className="btn-sec" onClick={onFermer}>Annuler</button>
              <span className="flex" />
              <button type="button" className="btn-or" onClick={generer} disabled={etat === 'calcul'}>
                {etat === 'calcul' ? <span className="rouet" /> : <Icone d={ETINCELLE} taille={17} epaisseur={1.6} />}
                {etat === 'calcul' ? "L'assistant prépare votre plan…" : 'Générer le plan'}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

function PanneauTache({ tache, fermes, filtre, onFermer, onEnregistrer, onSupprimer }) {
  useEchap(onFermer)
  const nouvelle = !tache.id
  const [t, setT] = useState({
    titre: '', type: 'autre', date: aujourdhuiIso(), priorite: 'normale', explication: '',
    exploitation: filtre !== 'toutes' ? filtre : fermes[0]?.id, ...tache,
  })
  const [erreurs, setErreurs] = useState({})
  const [confirmer, setConfirmer] = useState(false)
  const premier = useRef(null)
  useEffect(() => { premier.current?.focus() }, [])
  const changer = (champ, v) => { setT((x) => ({ ...x, [champ]: v })); setErreurs({}) }

  function enregistrer(e) {
    e.preventDefault()
    const err = {}
    if (!t.titre.trim()) err.titre = 'Décrivez la tâche.'
    if (!t.date) err.date = 'Choisissez une date.'
    if (Object.keys(err).length) return setErreurs(err)
    onEnregistrer({ ...t, titre: t.titre.trim(), exploitation: Number(t.exploitation) })
  }

  return (
    <div className="tiroir" role="dialog" aria-modal="true" aria-labelledby="titre-tache">
      <div className="tiroir-fond" onClick={onFermer} />
      <form className="tiroir-corps" onSubmit={enregistrer} noValidate>
        <div className="tiroir-tete">
          <div className="flex">
            <h2 id="titre-tache">{nouvelle ? 'Nouvelle tâche' : 'Modifier la tâche'}</h2>
            {!nouvelle && <p>{tache.source === 'assistant' ? "Proposée par l'assistant, modifiable librement." : 'Ajoutée par vous.'}</p>}
          </div>
          <button type="button" className="btn-icone discret" onClick={onFermer} aria-label="Fermer"><Icone nom="croix" taille={18} /></button>
        </div>
        <div className="tiroir-contenu">
          <label className="champ">
            <span>Tâche</span>
            <input ref={premier} className={'saisie' + (erreurs.titre ? ' err' : '')} value={t.titre} onChange={(e) => changer('titre', e.target.value)} maxLength={120} placeholder="Ex. : Désherber la parcelle est" />
            {erreurs.titre && <span className="msg-err">{erreurs.titre}</span>}
          </label>
          <label className="champ">
            <span>Exploitation</span>
            <select className="saisie" value={t.exploitation} onChange={(e) => changer('exploitation', Number(e.target.value))}>
              {fermes.map((f) => <option key={f.id} value={f.id}>{f.nom} · {f.culture_nom}</option>)}
            </select>
          </label>
          <div className="deux-col">
            <label className="champ">
              <span>Type</span>
              <select className="saisie" value={t.type} onChange={(e) => changer('type', e.target.value)}>
                {Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v.libelle}</option>)}
              </select>
            </label>
            <label className="champ">
              <span>Date</span>
              <input type="date" className={'saisie' + (erreurs.date ? ' err' : '')} value={t.date} onChange={(e) => changer('date', e.target.value)} />
              {erreurs.date && <span className="msg-err">{erreurs.date}</span>}
            </label>
          </div>
          <div className="champ" role="radiogroup" aria-label="Priorité">
            <span>Priorité</span>
            <div className="segments">
              {Object.entries(PRIORITES).map(([k, l]) => (
                <button key={k} type="button" role="radio" aria-checked={t.priorite === k} className={t.priorite === k ? 'on' : ''} onClick={() => changer('priorite', k)}>{l}</button>
              ))}
            </div>
          </div>
          <label className="champ">
            <span>Note <em>· facultatif</em></span>
            <textarea className="saisie zone" rows={3} maxLength={500} value={t.explication} onChange={(e) => changer('explication', e.target.value)} />
          </label>
          {!nouvelle && (
            <label className="case">
              <input type="checkbox" checked={t.faite} onChange={(e) => changer('faite', e.target.checked)} />
              Tâche faite
            </label>
          )}
        </div>
        <div className="tiroir-pied">
          {!nouvelle && (
            <button type="button" className={'btn-danger' + (confirmer ? ' plein' : '')} onClick={() => (confirmer ? onSupprimer(tache.id) : setConfirmer(true))}>
              {confirmer ? 'Confirmer la suppression' : 'Supprimer'}
            </button>
          )}
          <span className="flex" />
          <button type="button" className="btn-sec" onClick={onFermer}>Annuler</button>
          <button type="submit" className="btn-or">{nouvelle ? 'Ajouter' : 'Enregistrer'}</button>
        </div>
      </form>
    </div>
  )
}
