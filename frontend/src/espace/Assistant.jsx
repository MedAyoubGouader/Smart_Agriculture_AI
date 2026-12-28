import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useOutletContext, useParams } from 'react-router-dom'
import {
  ACTIONS, LIBELLES_CHAMPS, LONGUEUR_MAX_QUESTION, analyserTexte, chargerConversation, creerConversation,
  deciderProposition, envoyerQuestion, lignesProposition, lignesRetenues, listerConversations, messageErreur,
  regrouperConversations, suggestions, supprimerConversation,
} from './assistant.js'
import { useExploitations } from './donnees.js'
import { depuis, pluriel } from './format.js'
import { Icone } from './icones.jsx'
import { PRIORITES, TYPES } from './planning.js'
import { traceCulture } from './traces.js'

const dateCourte = (d) => new Date(d + 'T12:00:00').toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })

/*
 * « Assistant » : chat avec l'assistant agricole (modèle de langage interrogé par le serveur).
 * Historique des conversations à gauche, conversation à droite. L'assistant consulte les données de la plateforme
 * (exploitations, prévisions, historique officiel, météo, planning) et peut proposer un plan ou des modifications :
 * rien n'est enregistré sans l'accord de l'agriculteur (cartes « Ajouter au planning » / « Refuser »).
 * Arrivée depuis le Planning : location.state = { exploitation, question } (question pré-remplie, non envoyée).
 */
export default function Assistant() {
  const { id } = useParams()
  const idNum = id ? Number(id) : null
  const navigate = useNavigate()
  const location = useLocation()
  const { notifier, prenom } = useOutletContext()
  const { donnees: fermes } = useExploitations(0)

  const [conversations, setConversations] = useState(null)
  const [erreurListe, setErreurListe] = useState(false)
  const [occupe, setOccupe] = useState(false) // une question est en cours : on ne change pas de conversation
  const [histOuvert, setHistOuvert] = useState(false)

  const rafraichirListe = useCallback(() => {
    listerConversations().then((l) => { setConversations(l); setErreurListe(false) }).catch(() => setErreurListe(true))
  }, [])
  useEffect(rafraichirListe, [rafraichirListe])

  function ouvrir(chemin, state) {
    setHistOuvert(false)
    navigate(chemin, { state })
  }

  async function supprimer(c) {
    if (!window.confirm(`Supprimer la conversation « ${c.titre || 'Sans titre'} » ? Les tâches déjà ajoutées au planning restent.`)) return
    try {
      await supprimerConversation(c.id)
    } catch {
      return notifier("La conversation n'a pas pu être supprimée.")
    }
    rafraichirListe()
    if (c.id === idNum) navigate('/espace/assistant')
    notifier('Conversation supprimée')
  }

  // Conversation créée par le premier envoi : affichée telle quelle à sa nouvelle adresse, sans rechargement.
  const creee = useCallback((conversation) => {
    rafraichirListe()
    navigate(`/espace/assistant/${conversation.id}`, { replace: true, state: { conversation } })
  }, [navigate, rafraichirListe])

  const initiale = location.state?.conversation?.id === idNum ? location.state.conversation : null

  return (
    <div className="page asst">
      <div className="page-tete">
        <div className="flex">
          <div className="sur-titre">Conseils indicatifs · vous gardez la décision</div>
          <h1>Assistant agricole</h1>
        </div>
        <button type="button" className="btn-sec hist-mobile" onClick={() => setHistOuvert((o) => !o)} aria-expanded={histOuvert}>
          <Icone nom="horloge" taille={17} />Historique
        </button>
        <button type="button" className="btn-or" onClick={() => ouvrir('/espace/assistant')} disabled={occupe}>
          <Icone nom="plus" taille={18} epaisseur={1.8} />Nouvelle conversation
        </button>
      </div>

      <div className="asst-grille">
        <aside className={'carte-ap asst-hist' + (histOuvert ? ' ouvert' : '')} aria-label="Historique des conversations">
          <div className="sec-tete"><h2>Historique</h2></div>
          {erreurListe && <p className="sec-vide nu">Historique indisponible.</p>}
          {conversations == null && !erreurListe && <p className="sec-vide nu">Chargement…</p>}
          {conversations?.length === 0 && <p className="sec-vide nu">Vos conversations apparaîtront ici.</p>}
          {conversations && regrouperConversations(conversations).map(([groupe, liste]) => (
            <div key={groupe} className="asst-groupe">
              <div className="etiquette">{groupe}</div>
              {liste.map((c) => (
                <div key={c.id} className={'asst-conv' + (c.id === idNum ? ' on' : '')}>
                  <button type="button" className="flex coupe" onClick={() => ouvrir(`/espace/assistant/${c.id}`)} disabled={occupe}>
                    <b>{c.titre || 'Nouvelle conversation'}</b>
                    <small>{depuis(c.date_modification)} · {pluriel(Math.ceil(c.nombre_messages / 2), 'échange')}</small>
                  </button>
                  <button type="button" className="btn-icone discret" onClick={() => supprimer(c)} disabled={occupe} title="Supprimer" aria-label={`Supprimer « ${c.titre} »`}>
                    <Icone nom="corbeille" taille={16} />
                  </button>
                </div>
              ))}
            </div>
          ))}
        </aside>

        <Conversation
          key={idNum ?? 'nouvelle-' + location.key}
          id={idNum} initiale={initiale} fermes={fermes} prenom={prenom} notifier={notifier}
          depart={location.state?.exploitation ?? null} question={location.state?.question ?? ''}
          onOccupe={setOccupe} onCreee={creee} onReponse={rafraichirListe}
        />
      </div>
    </div>
  )
}

const rien = () => {}
// Nombre de lignes de la zone de saisie : selon les retours à la ligne et la longueur (question préparée), 6 au plus.
const hauteurSaisie = (texte, compacte) =>
  Math.min(6, Math.max(2, texte.split('\n').reduce((n, l) => n + Math.ceil((l.length || 1) / (compacte ? 38 : 75)), 0)))

/*
 * Une conversation (recréée à chaque changement d'adresse : son état repart de zéro).
 * Utilisée par la page et, en version `compacte`, par la bulle d'accès rapide (BulleAssistant.jsx).
 * `onDecision` : appelée après « Accepter » / « Refuser » (le planning a pu changer) ; `entete` : boutons en plus.
 * `initiale` : conversation qu'on vient de créer, affichée tout de suite ; l'API est relue dans tous les cas
 * (après un rechargement, l'état de navigation conservé par le navigateur peut être ancien).
 */
export function Conversation({
  id, initiale, fermes, prenom, notifier, depart = null, question = '', onCreee, onOccupe = rien, onReponse = rien,
  onDecision = rien, compacte = false, entete = null,
}) {
  const [conversation, setConversation] = useState(initiale)
  const [chargement, setChargement] = useState(id != null && !initiale)
  const [erreurConv, setErreurConv] = useState('')
  const [exploitationDepart, setExploitationDepart] = useState(depart)
  const [saisie, setSaisie] = useState(question)
  const [envoi, setEnvoi] = useState(null) // texte de la question en cours d'envoi
  const [erreurEnvoi, setErreurEnvoi] = useState('')
  const fil = useRef(null)
  const zone = useRef(null)

  useEffect(() => {
    if (id == null) return // nouvelle conversation (créée au premier envoi)
    let actif = true
    chargerConversation(id)
      .then((c) => actif && setConversation(c))
      .catch((e) => actif && setErreurConv(e?.response?.status === 404 ? 'Conversation introuvable.' : 'Conversation impossible à charger.'))
      .finally(() => actif && setChargement(false))
    return () => { actif = false }
  }, [id])

  // Question préparée (bouton du Planning) : le curseur est placé dans la zone de saisie.
  useEffect(() => {
    if (question) zone.current?.focus()
  }, [question])

  // Toujours voir le dernier message.
  useEffect(() => {
    if (fil.current) fil.current.scrollTop = fil.current.scrollHeight
  }, [conversation?.messages?.length, envoi])

  useEffect(() => onOccupe(Boolean(envoi)), [envoi, onOccupe])

  async function envoyer() {
    const texte = saisie.trim()
    if (!texte || envoi) return
    setEnvoi(texte)
    setErreurEnvoi('')
    setSaisie('')
    let courante = conversation
    let nouvelle = false
    try {
      if (!courante) {
        courante = { ...(await creerConversation(exploitationDepart)), messages: [] }
        nouvelle = true
      }
      const r = await envoyerQuestion(courante.id, texte)
      const suite = { ...courante, titre: r.titre, messages: [...courante.messages, ...r.messages] }
      setEnvoi(null)
      if (nouvelle) return onCreee(suite)
      setConversation(suite)
      onReponse()
    } catch (e) {
      // Le serveur annule tout le tour en cas d'échec : on rend la question pour pouvoir réessayer.
      if (nouvelle) supprimerConversation(courante.id).catch(() => {})
      setErreurEnvoi(messageErreur(e))
      setSaisie(texte)
      setEnvoi(null)
    }
  }

  function remplacerProposition(p) {
    setConversation((c) => ({
      ...c,
      messages: c.messages.map((m) => ({ ...m, propositions: m.propositions.map((x) => (x.id === p.id ? p : x)) })),
    }))
    onDecision(p)
  }

  const parId = new Map((fermes ?? []).map((f) => [f.id, f]))
  const exploitationConv = conversation ? parId.get(conversation.exploitation) : null
  const messages = conversation?.messages ?? []
  const vide = !chargement && !erreurConv && messages.length === 0 && !envoi

  return (
    <section className={'carte-ap asst-chat' + (compacte ? ' compacte' : '')} aria-label="Conversation">
      <div className="asst-chat-tete">
        <span className="flex coupe"><b>{conversation?.titre || 'Nouvelle conversation'}</b></span>
        {conversation ? (
          exploitationConv && (
            <span className="puce" title="Exploitation de départ">
              <Icone d={traceCulture(exploitationConv.culture, exploitationConv.categorie)} taille={14} epaisseur={1.5} />
              {exploitationConv.nom}
            </span>
          )
        ) : (
          fermes?.length > 0 && (
            <label className="asst-depart">
              <span>À propos de</span>
              <select className="saisie" value={exploitationDepart ?? ''} onChange={(e) => setExploitationDepart(e.target.value ? Number(e.target.value) : null)} disabled={Boolean(envoi)}>
                <option value="">Toutes mes exploitations</option>
                {fermes.map((f) => <option key={f.id} value={f.id}>{f.nom} · {f.culture_nom}</option>)}
              </select>
            </label>
          )
        )}
        {entete}
      </div>

      <div className="asst-fil" ref={fil} aria-live="polite">
        {chargement && <p className="sec-vide nu">Chargement…</p>}
        {erreurConv && <p className="bandeau-err">{erreurConv}</p>}
        {vide && (
          <div className="asst-accueil">
            <span className="vignette grande"><Icone nom="etincelle" taille={26} epaisseur={1.4} /></span>
            <h2>Bonjour {prenom}, comment puis-je vous aider ?</h2>
            <p>
              L'assistant consulte vos exploitations, les prévisions, l'historique officiel et la météo de votre gouvernorat.
              Il peut vous proposer un plan de travaux : rien n'est ajouté à votre planning sans votre accord.
            </p>
            <div className="asst-suggestions">
              {suggestions(fermes ?? [], exploitationDepart).slice(0, compacte ? 2 : undefined).map((s) => (
                <button key={s} type="button" onClick={() => { setSaisie(s); zone.current?.focus() }}>{s}</button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m) => (
          <Message key={m.id} m={m} onDecision={remplacerProposition} notifier={notifier} />
        ))}
        {envoi && (
          <>
            <div className="msg-bulle moi"><p>{envoi}</p></div>
            <Attente />
          </>
        )}
      </div>

      <form className="asst-saisie" onSubmit={(e) => { e.preventDefault(); envoyer() }}>
        {erreurEnvoi && <p className="bandeau-err">{erreurEnvoi}</p>}
        <div className="asst-zone">
          <textarea
            ref={zone} className="saisie zone" rows={hauteurSaisie(saisie, compacte)}
            maxLength={LONGUEUR_MAX_QUESTION} value={saisie} disabled={Boolean(envoi) || Boolean(erreurConv)}
            onChange={(e) => setSaisie(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); envoyer() } }}
            placeholder="Posez votre question sur vos cultures, la météo, les travaux à prévoir…"
            aria-label="Votre question"
          />
          <button type="submit" className="btn-or" disabled={!saisie.trim() || Boolean(envoi)} aria-label="Envoyer">
            {envoi ? <span className="rouet" /> : <Icone nom="envoyer" taille={18} epaisseur={1.7} />}
            <span className="lib">Envoyer</span>
          </button>
        </div>
        <p className="aide-champ">
          {compacte
            ? "Conseils indicatifs, issus d'un modèle de langage. Rien n'est ajouté au planning sans votre accord."
            : "Entrée pour envoyer, Maj + Entrée pour aller à la ligne. Conseils indicatifs, issus d'un modèle de langage : vérifiez-les sur le terrain. Votre nom, votre email et le nom de vos exploitations ne sont jamais transmis."}
        </p>
      </form>
    </section>
  )
}

function Attente() {
  const [long, setLong] = useState(false)
  useEffect(() => {
    const t = setTimeout(() => setLong(true), 8000)
    return () => clearTimeout(t)
  }, [])
  return (
    <div className="msg-bulle ia attente" role="status">
      <span className="points" aria-hidden="true"><i /><i /><i /></span>
      {long ? "Il prépare sa réponse : cela peut prendre jusqu'à une minute." : "L'assistant consulte vos données…"}
    </div>
  )
}

function TexteRiche({ texte }) {
  const ligne = (segs, i) => (
    <span key={i}>{segs.map((s, j) => (s.gras ? <b key={j}>{s.texte}</b> : s.texte))}</span>
  )
  const avecRetours = (lignes) => lignes.flatMap((l, i) => (i ? [<br key={'br' + i} />, ligne(l, i)] : [ligne(l, i)]))
  return analyserTexte(texte).map((b, i) => {
    if (b.type === 'ul') return <ul key={i}>{b.elements.map((e, j) => <li key={j}>{ligne(e, 0)}</li>)}</ul>
    if (b.type === 'ol') return <ol key={i}>{b.elements.map((e, j) => <li key={j}>{ligne(e, 0)}</li>)}</ol>
    if (b.type === 'titre') return <h3 key={i}>{avecRetours(b.lignes)}</h3>
    return <p key={i}>{avecRetours(b.lignes)}</p>
  })
}

function Message({ m, onDecision, notifier }) {
  if (m.role === 'user') {
    return <div className="msg-bulle moi"><p>{m.texte}</p></div>
  }
  return (
    <div className="msg-ia">
      <span className="vignette petite" aria-hidden="true"><Icone nom="etincelle" taille={16} epaisseur={1.5} /></span>
      <div className="flex">
        <div className="msg-bulle ia"><TexteRiche texte={m.texte} /></div>
        {m.propositions?.map((p) => <CarteProposition key={p.id} p={p} onDecision={onDecision} notifier={notifier} />)}
      </div>
    </div>
  )
}

const STATUTS = {
  en_attente: ['En attente de votre accord', 'attente'],
  acceptee: ['Accepté', 'ok'],
  refusee: ['Refusé', 'non'],
}

function CarteProposition({ p, onDecision, notifier }) {
  const lignes = lignesProposition(p)
  const [choix, setChoix] = useState(() => new Set(lignes.map((_, i) => i)))
  const [envoi, setEnvoi] = useState(false)
  const [erreur, setErreur] = useState('')
  const enAttente = p.statut === 'en_attente'
  const retenues = lignesRetenues(p)
  const estPlan = p.type === 'plan'
  const [libStatut, classeStatut] = STATUTS[p.statut] ?? STATUTS.en_attente

  const basculer = (i) => setChoix((c) => {
    const n = new Set(c)
    if (n.has(i)) n.delete(i)
    else n.add(i)
    return n
  })

  async function decider(decision) {
    setEnvoi(true)
    setErreur('')
    try {
      const maj = await deciderProposition(p.id, decision, choix.size === lignes.length ? null : choix)
      onDecision(maj)
      notifier(decision === 'refuser' ? 'Proposition refusée' : maj.contenu?.resultat || 'Proposition acceptée')
    } catch (e) {
      setErreur(e?.response?.data?.detail || "La décision n'a pas pu être enregistrée. Réessayez.")
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <article className={'carte-prop ' + classeStatut}>
      <div className="carte-prop-tete">
        <span className="vignette petite"><Icone nom={estPlan ? 'calendrier' : 'crayon'} taille={16} epaisseur={1.5} /></span>
        <span className="flex">
          <b>{estPlan ? 'Plan proposé' : 'Modifications proposées'}</b>
          {p.exploitation_nom && <small>{p.exploitation_nom} · {p.culture_nom} · {p.gouvernorat_nom}</small>}
        </span>
        <span className={'statut-prop ' + classeStatut}>{libStatut}</span>
      </div>
      {p.resume && <p className="carte-prop-resume">{p.resume}</p>}

      <div className="propositions">
        {lignes.map((l, i) => {
          const garde = enAttente ? choix.has(i) : retenues.has(i)
          const classe = 'proposition' + (garde ? ' on' : '') + (!enAttente && !garde ? ' ecartee' : '') + (enAttente ? '' : ' figee')
          const corps = estPlan ? <LignePlan t={l} /> : <LigneChangement c={l} />
          return enAttente ? (
            <label key={i} className={classe}>
              <input type="checkbox" checked={garde} onChange={() => basculer(i)} disabled={envoi} />
              {corps}
            </label>
          ) : (
            <div key={i} className={classe}>{corps}</div>
          )
        })}
      </div>

      {estPlan && p.contenu?.remplacer && enAttente && (
        <p className="aide-champ">Les tâches de l'assistant pas encore faites pour cette exploitation seront remplacées par ce plan.</p>
      )}
      {erreur && <p className="bandeau-err">{erreur}</p>}

      {enAttente ? (
        <div className="carte-prop-actions">
          <button type="button" className="btn-or" onClick={() => decider('accepter')} disabled={envoi || choix.size === 0}>
            {envoi ? <span className="rouet" /> : <Icone nom="coche" taille={17} epaisseur={2} />}
            {estPlan ? `Ajouter ${pluriel(choix.size, 'tâche')} au planning` : `Appliquer ${pluriel(choix.size, 'changement')}`}
          </button>
          <button type="button" className="btn-sec" onClick={() => decider('refuser')} disabled={envoi}>Refuser</button>
        </div>
      ) : (
        p.statut === 'acceptee' && (
          <p className="carte-prop-fin">
            <Icone nom="coche" taille={15} epaisseur={2.2} />
            <span className="flex">{p.contenu?.resultat}</span>
            <Link to="/espace/planning" className="lien-ap">Voir le planning</Link>
          </p>
        )
      )}
    </article>
  )
}

function LignePlan({ t }) {
  const type = TYPES[t.type] ?? TYPES.autre
  return (
    <>
      <span className="vignette petite"><Icone d={type.d} taille={16} epaisseur={1.5} /></span>
      <span className="flex">
        <b>{t.titre}</b>
        <small>{dateCourte(t.date)} · {type.libelle}{t.priorite === 'haute' ? ' · prioritaire' : ''}</small>
        {t.explication && <em>{t.explication}</em>}
      </span>
    </>
  )
}

function valeurChamp(champ, v) {
  if (champ === 'date') return dateCourte(v)
  if (champ === 'type') return (TYPES[v] ?? TYPES.autre).libelle
  if (champ === 'priorite') return PRIORITES[v] ?? v
  return v
}

function LigneChangement({ c }) {
  const champs = Object.entries(c.champs ?? {})
  const icone = c.action === 'supprimer' ? 'corbeille' : c.action === 'marquer_faite' ? 'coche' : 'crayon'
  return (
    <>
      <span className="vignette petite"><Icone nom={icone} taille={16} epaisseur={1.6} /></span>
      <span className="flex">
        <b>{ACTIONS[c.action] ?? c.action} · {c.titre_actuel}</b>
        {champs.map(([champ, v]) => (
          <small key={champ}>{LIBELLES_CHAMPS[champ] ?? champ} → {valeurChamp(champ, v)}</small>
        ))}
      </span>
    </>
  )
}
