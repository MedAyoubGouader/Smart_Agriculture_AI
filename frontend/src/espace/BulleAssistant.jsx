import { useCallback, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Conversation } from './Assistant.jsx'
import { useExploitations } from './donnees.js'
import { Icone } from './icones.jsx'

/*
 * Bulle d'accès rapide à l'assistant agricole, en bas à droite de l'espace agriculteur (sauf sur la page Assistant).
 * Le panneau garde sa conversation quand on le ferme ou qu'on change de page ; « Ouvrir en grand » mène à la page
 * Assistant (historique complet). Une proposition acceptée ici recharge le planning affiché (onPlanningModifie).
 */
export default function BulleAssistant({ prenom, notifier, onPlanningModifie }) {
  const { pathname } = useLocation()
  const [ouvert, setOuvert] = useState(false)
  const [monte, setMonte] = useState(false) // panneau gardé en mémoire après la première ouverture
  const surPageAssistant = pathname.startsWith('/espace/assistant')

  useEffect(() => {
    if (!ouvert) return
    const echap = (e) => e.key === 'Escape' && setOuvert(false)
    document.addEventListener('keydown', echap)
    return () => document.removeEventListener('keydown', echap)
  }, [ouvert])

  if (surPageAssistant) return null
  return (
    <>
      {monte && (
        <PanneauBulle
          visible={ouvert} prenom={prenom} notifier={notifier}
          onPlanningModifie={onPlanningModifie} onFermer={() => setOuvert(false)}
        />
      )}
      <button
        type="button" className={'bulle-asst' + (ouvert ? ' ouvert' : '')} aria-expanded={ouvert}
        aria-label={ouvert ? "Fermer l'assistant" : "Ouvrir l'assistant agricole"} title="Assistant agricole"
        onClick={() => { setMonte(true); setOuvert((o) => !o) }}
      >
        <Icone nom={ouvert ? 'croix' : 'etincelle'} taille={24} epaisseur={1.6} />
      </button>
    </>
  )
}

function PanneauBulle({ visible, prenom, notifier, onPlanningModifie, onFermer }) {
  const navigate = useNavigate()
  const { donnees: fermes } = useExploitations(0)
  const [conversation, setConversation] = useState({ id: null, initiale: null, cle: 0 })
  const [occupe, setOccupe] = useState(false)

  const creee = useCallback((c) => setConversation((x) => ({ ...x, id: c.id, initiale: c })), [])
  const nouvelle = () => setConversation((x) => ({ id: null, initiale: null, cle: x.cle + 1 }))
  function ouvrirEnGrand() {
    onFermer()
    navigate(conversation.id ? `/espace/assistant/${conversation.id}` : '/espace/assistant')
  }

  const boutons = (
    <span className="bulle-asst-boutons">
      <button type="button" className="btn-icone discret" onClick={nouvelle} disabled={occupe} title="Nouvelle conversation" aria-label="Nouvelle conversation">
        <Icone nom="plus" taille={17} epaisseur={1.8} />
      </button>
      <button type="button" className="btn-icone discret" onClick={ouvrirEnGrand} disabled={occupe} title="Ouvrir en grand (avec l'historique)" aria-label="Ouvrir en grand">
        <Icone nom="agrandir" taille={17} />
      </button>
      <button type="button" className="btn-icone discret" onClick={onFermer} title="Fermer" aria-label="Fermer">
        <Icone nom="croix" taille={17} />
      </button>
    </span>
  )

  return (
    <div className="bulle-asst-panneau" role="dialog" aria-label="Assistant agricole" hidden={!visible}>
      <Conversation
        key={conversation.id ?? 'nouvelle-' + conversation.cle}
        id={conversation.id} initiale={conversation.initiale} fermes={fermes} prenom={prenom} notifier={notifier}
        onCreee={creee} onOccupe={setOccupe} onDecision={onPlanningModifie} compacte entete={boutons}
      />
    </div>
  )
}
