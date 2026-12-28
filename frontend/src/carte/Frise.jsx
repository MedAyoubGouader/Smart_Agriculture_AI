import {
  MESSAGE_HISTORIQUE, campagne, campagnePrevision, couverture, fmt, previsionNationale, serieNationale, serieNationaleEstimee,
} from './donnees.js'
import { Icone } from './elements.jsx'

// Libellé court d'une campagne pour l'axe : 2019-20.
const court = (y) => `${y - 1}-${String(y).slice(2)}`

// Frise des campagnes observées de la culture affichée (années variables selon la culture) + la campagne en prévision.
// Visiteur : la prévision est verrouillée et ouvre la fenêtre de connexion.
// Culture sans modèle (`sansModele`) : pas de case « Prévision », la dernière campagne observée est montrée.
export default function Frise({ culture, annees, annee: anneeChoisie, prevision, sansModele, visiteur, enLecture, onAnnee, onLecture, onVerrou }) {
  const annee = sansModele && anneeChoisie === 'pred' && annees.length ? annees.at(-1) : anneeChoisie
  const s = serieNationale(culture)
  // Campagnes incomplètes (peu de gouvernorats officiels) : pour un compte, valeur complétée par le modèle.
  const e = serieNationaleEstimee(culture)
  const p = prevision ? previsionNationale(culture) : null
  const max = Math.max(...annees.map((y) => s[y] ?? e[y] ?? 0), p ?? 0, 0.001)
  const titre = (y) => {
    if (s[y] != null) return `Campagne ${campagne(y)} · ${fmt(s[y])} t/ha (ensemble des gouvernorats observés)`
    const n = couverture(culture, y)
    const partiel = `statistiques officielles partielles (${n} gouvernorat${n > 1 ? 's' : ''})`
    return e[y] != null
      ? `Campagne ${campagne(y)} · ${fmt(e[y])} t/ha · ${partiel}, complétées par les estimations du modèle`
      : `Campagne ${campagne(y)} · ${partiel}`
  }
  const enPrevision = annee === 'pred'
  // 5 repères régulièrement espacés sur l'axe.
  const reperes = annees.length > 1
    ? [...new Set([0, 1, 2, 3, 4].map((k) => annees[Math.round((k * (annees.length - 1)) / 4)]))]
    : annees
  return (
    <div className="ui tl glass">
      <button type="button" className="play" title={enLecture ? 'Pause' : 'Lecture'} onClick={onLecture} disabled={!annees.length}>
        <Icone nom={enLecture ? 'pause' : 'lecture'} taille={16} />
      </button>
      <div className="tl-cur">
        <div className="lbl">{enPrevision ? 'Prévision' : s[annee] == null ? 'Campagne passée · données partielles' : 'Campagne observée'}</div>
        <div className="y num">{campagne(annee)}</div>
      </div>
      <div className="tl-track">
        <div className="tl-bars">
          {annees.length ? annees.map((y) => (
            <button
              key={y}
              type="button"
              className={[annee === y ? 'on' : '', s[y] == null ? (e[y] != null ? 'estime' : 'partiel') : ''].join(' ').trim()}
              title={titre(y)}
              aria-label={`Campagne ${campagne(y)}`}
              onClick={() => onAnnee(y)}
            >
              <i style={{ height: `${Math.max(8, ((s[y] ?? e[y] ?? 0) / max) * 100)}%` }} />
            </button>
          )) : <span className="tl-vide">Pas d’historique officiel pour cette culture</span>}
        </div>
        <div className="tl-ax num">
          {reperes.map((y) => <span key={y}>{court(y)}</span>)}
        </div>
      </div>
      <div className="tl-sep" />
      {sansModele ? (
        <button type="button" className="tl-pred" disabled title={MESSAGE_HISTORIQUE} aria-label={MESSAGE_HISTORIQUE}>
          <span className="a">Pas de prévision</span>
          <span className="b">historique seul</span>
        </button>
      ) : visiteur ? (
        <button type="button" className="tl-pred verrou" onClick={onVerrou} title="Connectez-vous pour voir les prévisions">
          <span className="a"><Icone nom="cadenas" taille={12} /> Prévision</span>
          <span className="b num">{campagnePrevision()}</span>
        </button>
      ) : (
        <button type="button" className={`tl-pred ${enPrevision ? 'on' : ''}`} onClick={() => onAnnee('pred')}
          disabled={!prevision} title={prevision ? undefined : 'Pas de prévision régionale pour cette culture'}>
          <span className="a">Prévision</span>
          <span className="b num">{campagnePrevision()}</span>
        </button>
      )}
    </div>
  )
}
