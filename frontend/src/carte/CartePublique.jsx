import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth.js'
import CarteLeaflet from './CarteLeaflet.jsx'
import Catalogue from './Catalogue.jsx'
import {
  aHistorique, aPrevisionRegionale, anneeHistorique, anneesCulture, assurer, autreCulture, campagne, campagnePrevision,
  catalogue, actualiserCatalogue, cleCatalogue, codesCultures, culture, cultureParDefaut, derniereAnnee, erreurChargement, pret,
  sansModele, titreCouche, useDonnees, valeursSequentielles,
} from './donnees.js'
import { Icone } from './elements.jsx'
import EspaceTravail from './EspaceTravail.jsx'
import FicheRegion from './FicheRegion.jsx'
import Frise from './Frise.jsx'
import ModaleCompte from './ModaleCompte.jsx'
import Recherche from './Recherche.jsx'
import './carte.css'

const FONDS = [
  ['sombre', 'Carte sombre', 'linear-gradient(135deg,#1c2420,#2c3630)'],
  ['terre', 'Terre désaturée', 'linear-gradient(135deg,#5b5440,#3a3a2c)'],
  ['aucun', 'Sans fond', '#0B110E'],
]
// « Dernière campagne observée » de la culture affichée (le visiteur démarre là, les années varient selon la culture).
const DERNIERE = 'derniere'
let compteurCouches = 0
const nouvelleCouche = (o) => ({ uid: ++compteurCouches, visible: true, opacity: 0.78, open: true, ...o })

/*
 * Carte publique, alimentée par l'API.
 * - Visiteur (sans compte) : uniquement l'historique officiel ; les prévisions sont affichées verrouillées et
 *   ouvrent la fenêtre de connexion (la route API des prévisions exige un compte).
 * - Connecté : prévisions de la campagne à venir en plus (rendement prédit, intervalle, risque).
 * Le composant est recréé à la connexion / déconnexion (voir App.jsx) : il démarre toujours dans le bon mode.
 */
export default function CartePublique() {
  useDonnees()
  useEffect(() => {
    actualiserCatalogue()
    window.addEventListener('focus', actualiserCatalogue)
    return () => window.removeEventListener('focus', actualiserCatalogue)
  }, [])
  if (!pret()) {
    return (
      <div className="cp" data-fond="sombre">
        <div className="chargement-carte" role="status">
          {erreurChargement() ? 'Serveur injoignable : impossible de charger les données de la carte.' : 'Chargement des données…'}
        </div>
      </div>
    )
  }
  return <CarteChargee key={codesCultures().join(',')} />
}

function CarteChargee() {
  const version = useDonnees()
  const { utilisateur, deconnexion } = useAuth()
  const prevision = Boolean(utilisateur)
  const navigate = useNavigate()
  const location = useLocation()
  const carte = useRef(null)
  // Fenêtre de compte : null (fermée), 'connexion' ou 'inscription'. Une page protégée peut demander son ouverture.
  const [compte, setCompte] = useState(() => (utilisateur ? null : (location.state?.auth ?? null)))
  const [motif, setMotif] = useState(null)
  const suivant = location.state?.suivant

  const [geo, setGeo] = useState(null)
  const [couches, setCouches] = useState(() => {
    const defaut = cultureParDefaut()
    return [
      prevision && aPrevisionRegionale(defaut)
        ? nouvelleCouche({ kind: 'pred', crop: defaut, ind: 'yield' })
        : nouvelleCouche({ kind: 'hist', metric: 'rendement', crop: defaut }),
      nouvelleCouche({ kind: 'admin', opacity: 0.6, open: false }),
    ]
  })
  const [anneeChoisie, setAnneeBrute] = useState(prevision ? 'pred' : DERNIERE)
  const [selection, setSelection] = useState(null)
  const [comparaison, setComparaison] = useState(false)
  const [cultureB, setCultureB] = useState(null)
  const [fond, setFond] = useState('sombre')
  const [menuFond, setMenuFond] = useState(false)
  const [menuCouche, setMenuCouche] = useState(null)
  const [enLecture, setEnLecture] = useState(false)
  const [panneauOuvert, setPanneauOuvert] = useState(() => window.innerWidth > 760)
  const [catalogueOuvert, setCatalogue] = useState(null) // null = fermé, sinon { sel }
  const [message, setMessage] = useState(null)

  // Contours des 24 gouvernorats (pcode, nom, nom_ar).
  useEffect(() => {
    fetch('/geo/gouvernorats.geojson').then((r) => r.json()).then(setGeo)
  }, [])
  const regions = useMemo(() => {
    const r = {}
    geo?.features.forEach((f) => { r[f.properties.pcode] = f.properties })
    return r
  }, [geo])
  const pcodes = useMemo(() => Object.keys(regions).sort(), [regions])
  const listeRegions = useMemo(() => Object.values(regions).sort((a, b) => a.nom.localeCompare(b.nom, 'fr')), [regions])

  // Couche de référence (fiche, frise, comparaison) : la prédiction régionale visible la plus haute si connecté,
  // sinon la couche historique visible la plus haute.
  const couchePrincipale = couches.find((l) =>
    l.visible && ((prevision && l.kind === 'pred' && aPrevisionRegionale(l.crop)) || (l.kind === 'hist' && l.crop)))
  const cultureFiche = couchePrincipale?.crop ?? couches.find((l) => l.crop)?.crop ?? cultureParDefaut()
  const filtreComparaison = couchePrincipale?.kind === 'hist' ? aHistorique : aPrevisionRegionale
  const cultureComparee = cultureB && cultureB !== cultureFiche && filtreComparaison(cultureB)
    ? cultureB
    : autreCulture(cultureFiche, filtreComparaison)
  const annees = anneesCulture(cultureFiche)
  const annee = anneeChoisie === DERNIERE ? (derniereAnnee(cultureFiche) ?? 'pred') : anneeChoisie

  // Données nécessaires aux couches affichées (chargées une fois, puis gardées).
  useEffect(() => {
    assurer([...couches.map((l) => l.crop), cultureFiche, comparaison ? cultureComparee : null], prevision)
  }, [couches, cultureFiche, cultureComparee, comparaison, prevision, version])

  // Petit message temporaire en bas de l'écran.
  const minuteurMessage = useRef(null)
  const afficherMessage = useCallback((texte, duree = 2400) => {
    setMessage(texte)
    clearTimeout(minuteurMessage.current)
    minuteurMessage.current = setTimeout(() => setMessage(null), duree)
  }, [])
  // Message d'accueil après connexion : affiché une fois, puis on efface l'état de navigation.
  useEffect(() => {
    if (!location.state?.bienvenue) return
    // Pas d'annulation au nettoyage : effacer l'état de navigation relance cet effet, le message doit survivre.
    setTimeout(() => afficherMessage(`Connecté : les prévisions ${campagnePrevision()} sont affichées`, 3500), 0)
    navigate(location.pathname, { replace: true, state: null })
  }, [location.state, location.pathname, navigate, afficherMessage])

  const verrouPrevision = useCallback(() => {
    setEnLecture(false)
    setCatalogue(null)
    setMotif(`Les prévisions ${campagnePrevision()} sont réservées aux comptes (gratuits).`)
    setCompte('connexion')
  }, [])

  // Le risque n'existe que pour la campagne en prévision : on repasse alors sur « Rendement ».
  const setAnnee = (y) => {
    if (y !== 'pred' && couches.some((l) => l.kind === 'pred' && l.ind === 'risk')) {
      setCouches(couches.map((l) => (l.kind === 'pred' && l.ind === 'risk' ? { ...l, ind: 'yield' } : l)))
      afficherMessage('Risque disponible uniquement en prévision — indicateur « Rendement »')
    }
    setAnneeBrute(y)
  }

  // Lecture animée de la frise (le visiteur s'arrête sur la dernière campagne observée).
  useEffect(() => {
    if (!enLecture) return
    const t = setInterval(() => {
      setAnneeBrute((y) => {
        const i = y === 'pred' || y === DERNIERE ? 0 : annees.indexOf(y) + 1
        if (i >= annees.length) {
          setEnLecture(false)
          return prevision ? 'pred' : DERNIERE
        }
        return annees[i]
      })
    }, 700)
    return () => clearInterval(t)
  }, [enLecture, prevision, annees])

  const entrerComparaison = useCallback(() => {
    if (!couchePrincipale) {
      afficherMessage(prevision ? 'Ajoutez une couche de prédiction pour comparer' : 'Ajoutez une couche « Rendement observé » pour comparer')
      return
    }
    if (cultureComparee === couchePrincipale.crop) {
      afficherMessage('Aucune autre culture comparable')
      return
    }
    setComparaison(true)
    if (window.innerWidth <= 760) setSelection(null)
  }, [couchePrincipale, cultureComparee, prevision, afficherMessage])

  // La comparaison n'a de sens que s'il reste une couche de référence visible.
  const comparaisonActive = comparaison && Boolean(couchePrincipale)

  // Comparaison de valeurs observées : les deux côtés partagent le même dégradé pour être comparables.
  const echelle = useMemo(() => {
    if (!comparaisonActive || couchePrincipale.kind !== 'hist' || !pcodes.length) return null
    const a = valeursSequentielles(couchePrincipale, annee, pcodes)
    const b = valeursSequentielles({ ...couchePrincipale, crop: cultureComparee }, annee, pcodes)
    return { min: Math.min(a.min, b.min), max: Math.max(a.max, b.max) }
    // version : les valeurs changent quand les données arrivent.
  }, [comparaisonActive, couchePrincipale, annee, cultureComparee, pcodes, version]) // eslint-disable-line react-hooks/exhaustive-deps
  const couchesAffichees = useMemo(
    () => (echelle ? couches.map((l) => (l.uid === couchePrincipale.uid ? { ...l, echelle } : l)) : couches),
    [couches, echelle, couchePrincipale],
  )
  const coucheReference = echelle ? { ...couchePrincipale, echelle } : couchePrincipale

  const selectionner = useCallback((pcode, voler) => {
    setSelection(pcode)
    if (voler) setTimeout(() => carte.current?.voler(pcode), 50)
  }, [])

  // Le découpage de l'écran partagé suit l'ouverture des panneaux.
  useEffect(() => {
    carte.current?.majDecoupe()
  }, [panneauOuvert, selection])

  // Fermer les menus au clic extérieur, Échap pour fermer fenêtre / catalogue / comparaison / fiche.
  useEffect(() => {
    const clic = (e) => {
      if (!e.target.closest('.field')) setMenuCouche(null)
      if (!e.target.closest('.fond-carte')) setMenuFond(false)
    }
    const touche = (e) => {
      if (e.key !== 'Escape') return
      if (compte) setCompte(null)
      else if (catalogueOuvert) setCatalogue(null)
      else if (comparaisonActive) setComparaison(false)
      else if (selection) setSelection(null)
    }
    document.addEventListener('click', clic)
    document.addEventListener('keydown', touche)
    return () => {
      document.removeEventListener('click', clic)
      document.removeEventListener('keydown', touche)
    }
  }, [compte, catalogueOuvert, comparaisonActive, selection])

  const actions = {
    modifier: (uid, modif) => setCouches((cs) => cs.map((l) => (l.uid === uid ? { ...l, ...modif } : l))),
    basculerMenu: (uid) => setMenuCouche((m) => (m === uid ? null : uid)),
    choisirCulture: (uid, k) => {
      setCouches((cs) => cs.map((l) => (l.uid === uid ? {
        ...l, crop: k, ind: l.kind === 'pred' && culture(k).prevision?.version_modele === 'dattes_v1' ? 'anom' : l.ind,
      } : l)))
      setMenuCouche(null)
      if (comparaison && cultureB === k) setCultureB(null)
      // Une campagne observée absente de la nouvelle culture : on revient à sa dernière campagne.
      if (typeof anneeChoisie === 'number') setAnneeBrute(prevision ? 'pred' : DERNIERE)
    },
    choisirIndicateur: (uid, k) => {
      setCouches((cs) => cs.map((l) => (l.uid === uid ? { ...l, ind: k } : l)))
      if (k === 'risk' && annee !== 'pred') {
        setEnLecture(false)
        setAnneeBrute('pred')
        afficherMessage('Le risque est calculé pour la campagne en prévision')
      }
    },
    retirer: (uid) => setCouches((cs) => cs.filter((l) => l.uid !== uid)),
    aPropos: (l) => setCatalogue({ sel: cleCatalogue(l) }),
    comparer: entrerComparaison,
    deplacer: (source, cible) =>
      setCouches((cs) => {
        const de = cs.findIndex((l) => l.uid === source)
        const vers = cs.findIndex((l) => l.uid === cible)
        if (de < 0 || vers < 0 || de === vers) return cs
        const copie = [...cs]
        const [m] = copie.splice(de, 1)
        copie.splice(vers, 0, m)
        return copie
      }),
  }

  function ajouterCouche(cle) {
    const d = catalogue()[cle]
    if (!prevision && d.couche.kind === 'pred') return verrouPrevision()
    setCouches((cs) => [nouvelleCouche({ ...d.couche }), ...cs])
    setCatalogue(null)
    setPanneauOuvert(true)
    afficherMessage(`« ${d.titre} » ajoutée à la carte`)
  }

  async function partager() {
    try {
      await navigator.clipboard.writeText(window.location.href)
    } catch {
      // Le presse-papiers peut être refusé par le navigateur : le message reste informatif.
    }
    afficherMessage('Lien de la vue copié')
  }

  const classes = ['cp', panneauOuvert ? '' : 'ws-ferme', selection ? 'fiche-ouverte' : '', comparaisonActive ? 'comparaison' : '']
  // Cultures proposées dans l'écran partagé : même type de couche que la couche de référence.
  const optionsB = codesCultures().filter((c) => c !== cultureFiche && filtreComparaison(c))
  const anneeBarre = couchePrincipale?.kind === 'hist' ? anneeHistorique(couchePrincipale.crop, annee) : annee

  return (
    <div className={classes.filter(Boolean).join(' ')} data-fond={fond}>
      <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true">
        <defs>
          <pattern id="hachures" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="#535A53" />
            <line x1="0" y1="0" x2="0" y2="6" stroke="#959C94" strokeWidth="2" />
          </pattern>
          <filter id="halo" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur in="SourceAlpha" stdDeviation="3" result="b" />
            <feFlood floodColor="#FFF1CC" floodOpacity=".9" />
            <feComposite in2="b" operator="in" />
            <feMerge><feMergeNode /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>
      </svg>

      <CarteLeaflet
        ref={carte}
        geo={geo}
        regions={regions}
        pcodes={pcodes}
        couches={couchesAffichees}
        annee={annee}
        version={version}
        selection={selection}
        comparaison={comparaisonActive}
        couchePrincipale={coucheReference}
        cultureB={cultureComparee}
        optionsB={optionsB}
        onCultureB={setCultureB}
        panneauOuvert={panneauOuvert}
        ficheOuverte={Boolean(selection)}
        onSelection={selectionner}
      />
      <div className="vignette" />

      <header className="ui top glass">
        <div className="logo">
          <div className="mark"><i /></div>
          <span className="tx">Smart Agriculture AI</span>
          <small>Tunisie</small>
        </div>
        <Recherche regions={listeRegions} culture={cultureFiche} prevision={prevision} onChoisir={(p) => selectionner(p, true)} />
        <div className="sp" />
        {utilisateur ? (
          <>
            <button type="button" className="btn-ghost" onClick={deconnexion}>Déconnexion</button>
            <button type="button" className="btn-gold" onClick={() => navigate('/espace')}>Mon espace</button>
          </>
        ) : (
          <>
            <button type="button" className="btn-ghost" onClick={() => { setMotif(null); setCompte('connexion') }}>Se connecter</button>
            <button type="button" className="btn-gold inscription" onClick={() => { setMotif(null); setCompte('inscription') }}>Créer un compte</button>
          </>
        )}
      </header>

      {panneauOuvert ? (
        <EspaceTravail
          couches={couches}
          annee={annee}
          pcodes={pcodes}
          prevision={prevision}
          menu={menuCouche}
          actions={actions}
          onFermer={() => setPanneauOuvert(false)}
          onExplorer={() => setCatalogue({ sel: null })}
          onVerrou={verrouPrevision}
        />
      ) : (
        <button type="button" className="ui ws-tab glass" onClick={() => setPanneauOuvert(true)}>
          <Icone nom="couches" />Espace de travail <span className="num" style={{ color: 'var(--dim)' }}>· {couches.length}</span>
        </button>
      )}

      <div className="ui ctrl">
        <div className="zgrp glass">
          <button type="button" className="rb" onClick={() => carte.current?.zoomAvant()}><Icone nom="plus" /><span className="tt">Zoom avant</span></button>
          <button type="button" className="rb" onClick={() => carte.current?.zoomArriere()}><Icone nom="moins" /><span className="tt">Zoom arrière</span></button>
        </div>
        <button type="button" className="rb glass boussole" onClick={() => afficherMessage('Carte orientée nord en haut')}><Icone nom="boussole" /><span className="tt">Nord en haut</span></button>
        <button type="button" className="rb glass" onClick={() => carte.current?.recentrer()}><Icone nom="cible" /><span className="tt">Recentrer sur la Tunisie</span></button>
        <div className="fond-carte" style={{ position: 'relative' }}>
          <button type="button" className="rb glass" onClick={() => setMenuFond((o) => !o)}><Icone nom="couches" /><span className="tt">Fond de carte</span></button>
          {menuFond && (
            <div className="bmenu on glass">
              <div className="lbl" style={{ padding: '6px 8px' }}>Fond de carte</div>
              {FONDS.map(([k, t, bg]) => (
                <button key={k} type="button" className={fond === k ? 'sel' : ''} onClick={() => setFond(k)}>
                  <span className="bth" style={{ background: bg }} />{t}
                </button>
              ))}
            </div>
          )}
        </div>
        <button type="button" className="rb glass" onClick={partager}><Icone nom="lien" /><span className="tt">Partager la vue</span></button>
      </div>

      {comparaisonActive && (
        <div className="ui cmpbar glass">
          <Icone nom="partage" />
          <span>{titreCouche(couchePrincipale, annee)[0]} · {couchePrincipale.ind === 'hist' ? 'toutes campagnes' : campagne(anneeBarre)}</span>
          <button type="button" className="btn-ghost" style={{ height: 30 }} onClick={() => setComparaison(false)}>
            Quitter <Icone nom="croix" />
          </button>
        </div>
      )}

      <Frise
        culture={cultureFiche}
        annees={annees}
        annee={annee}
        prevision={prevision && aPrevisionRegionale(cultureFiche)}
        sansModele={sansModele(cultureFiche)}
        visiteur={!prevision}
        enLecture={enLecture}
        onAnnee={(y) => { setEnLecture(false); setAnnee(y) }}
        onVerrou={verrouPrevision}
        onLecture={() => {
          if (enLecture) return setEnLecture(false)
          if (!annees.length) return
          if (annee === 'pred' || annee === annees.at(-1)) setAnnee(annees[0])
          setEnLecture(true)
        }}
      />

      {selection && (
        <FicheRegion
          pcode={selection}
          region={regions[selection]}
          culture={cultureFiche}
          annee={annee}
          prevision={prevision}
          cultureComparee={cultureComparee}
          onFermer={() => setSelection(null)}
          onComparer={entrerComparaison}
          onVerrou={verrouPrevision}
        />
      )}

      {catalogueOuvert && (
        <Catalogue
          geo={geo}
          pcodes={pcodes}
          selectionInitiale={catalogueOuvert.sel}
          cleesSurCarte={couches.map(cleCatalogue)}
          prevision={prevision}
          onAjouter={ajouterCouche}
          onFermer={() => setCatalogue(null)}
          onVerrou={verrouPrevision}
        />
      )}

      {compte && !utilisateur && (
        <ModaleCompte
          onglet={compte}
          motif={motif}
          onOnglet={setCompte}
          onFermer={() => { setCompte(null); setMotif(null) }}
          onConnecte={() => {
            setCompte(null)
            // On reste sur la carte, qui repart en mode prévision (sauf si une page protégée attendait la connexion).
            if (suivant) navigate(suivant)
            else navigate('/', { replace: true, state: { bienvenue: true } })
          }}
        />
      )}

      <div className={`toast glass ${message ? 'on' : ''}`} role="status">{message}</div>
    </div>
  )
}
