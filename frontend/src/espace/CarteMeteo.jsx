import { useState } from 'react'
import { useMeteo, useReferentiels } from './donnees.js'
import { fmt } from './format.js'
import { Icone } from './icones.jsx'

// Icônes du temps (tracés 24 × 24, même trait que les autres icônes de l'espace).
const NUAGE_HAUT = 'M4 14.9A7 7 0 1 1 15.7 8h1.8a4.5 4.5 0 0 1 2.5 8.2'
const ICONES = {
  soleil: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M6.3 17.7l-1.4 1.4M19.1 4.9l-1.4 1.4',
  soleil_nuit: 'M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9z',
  peu_nuageux: 'M12 2v2M4.9 4.9l1.4 1.4M20 12h2M19.1 4.9l-1.4 1.4M15.9 12.7a4 4 0 0 0-5.9-4.1M13 22H7a5 5 0 1 1 4.9-6H13a3 3 0 0 1 0 6z',
  peu_nuageux_nuit: 'M13 16a3 3 0 1 1 0 6H7a5 5 0 1 1 4.9-6zM10.1 9A6 6 0 0 1 16 4a4 4 0 0 0 6 6 6 6 0 0 1-3 5.2',
  nuageux: 'M17.5 19H9a7 7 0 1 1 6.7-9h1.8a4.5 4.5 0 1 1 0 9z',
  brouillard: NUAGE_HAUT + 'M16 17H7M17 21H9',
  pluie: NUAGE_HAUT + 'M16 14v6M8 14v6M12 16v6',
  neige: NUAGE_HAUT + 'M8 15h.01M8 19h.01M12 17h.01M12 21h.01M16 15h.01M16 19h.01',
  orage: 'M6 16.3A7 7 0 1 1 15.7 8h1.8a4.5 4.5 0 0 1 .5 9M13 12l-3 5h4l-3 5',
}
const PLUIE = ICONES.pluie
const VENT = 'M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2M9.6 4.6A2 2 0 1 1 11 8H2M12.6 19.4A2 2 0 1 0 14 16H2'
const HUMIDITE = 'M7 16.3c2.2 0 4-1.8 4-4 0-1.2-.6-2.3-1.7-3.2S7.3 6.8 7 5.3c-.3 1.5-1.1 2.8-2.3 3.8S3 11.1 3 12.3c0 2.2 1.8 4 4 4zM12.6 6.6A11 11 0 0 0 14 3c.5 2.5 2 4.9 4 6.5s3 3.5 3 5.5a7 7 0 0 1-11.9 5'

const jourSemaine = (date, i) =>
  i === 0 ? "Aujourd'hui" : i === 1 ? 'Demain' : new Date(date + 'T12:00:00').toLocaleDateString('fr-FR', { weekday: 'long' })
const degres = (v) => (v == null ? '—' : `${fmt(v, 0)}°`)

/**
 * Carte « Météo du jour » des tableaux de bord.
 * `gouvernorats` = gouvernorats des exploitations (onglets) ; vide → menu des 24 gouvernorats, Tunis par défaut.
 */
export default function CarteMeteo({ gouvernorats = [] }) {
  const { referentiels } = useReferentiels()
  const [choix, setChoix] = useState(null)
  const onglets = gouvernorats.length > 0
  const pcode = onglets
    ? (gouvernorats.some((g) => g.pcode === choix) ? choix : gouvernorats[0].pcode)
    : (choix ?? 'TN11')
  const { donnees, erreur } = useMeteo(pcode)
  const m = donnees?.pcode === pcode ? donnees : null // pas l'ancien gouvernorat pendant le chargement

  const auj = m?.jours[0]
  // Alertes d'aujourd'hui et des deux jours suivants (gel demain, fortes pluies après-demain…).
  const alertes = m ? m.jours.slice(0, 3).flatMap((j, i) => j.alertes.map((a) => ({ ...a, jour: jourSemaine(j.date, i) }))) : []

  return (
    <section className="carte-ap meteo" aria-labelledby="titre-meteo">
      <div className="sec-tete">
        <h2 id="titre-meteo">Météo du jour</h2>
        <span className="flex" />
        {onglets ? (
          gouvernorats.length > 1 && (
            <div className="meteo-onglets" role="group" aria-label="Gouvernorat">
              {gouvernorats.map((g) => (
                <button key={g.pcode} type="button" className={g.pcode === pcode ? 'on' : ''} aria-pressed={g.pcode === pcode} onClick={() => setChoix(g.pcode)}>
                  {g.nom}
                </button>
              ))}
            </div>
          )
        ) : (
          <select className="saisie meteo-choix" value={pcode} onChange={(e) => setChoix(e.target.value)} aria-label="Gouvernorat">
            {(referentiels?.gouvernorats ?? [{ pcode: 'TN11', nom: 'Tunis' }]).map((g) => <option key={g.pcode} value={g.pcode}>{g.nom}</option>)}
          </select>
        )}
      </div>

      {!m && (
        <p className="sec-vide">
          {erreur ? 'Météo indisponible pour le moment. Réessayez plus tard.' : 'Chargement de la météo…'}
        </p>
      )}

      {m && (
        <>
          <div className="meteo-corps">
            <div className="meteo-actuel">
              <span className="meteo-icone"><Icone d={ICONES[m.actuel.icone] ?? ICONES.nuageux} taille={46} epaisseur={1.3} /></span>
              <div>
                <div className="meteo-temp">{m.actuel.temperature_c == null ? '—' : fmt(m.actuel.temperature_c, 0)}<small>°C</small></div>
                <div className="meteo-desc">{m.actuel.description} · {m.gouvernorat}</div>
                <div className="meteo-minmax">Min. {degres(auj.temp_min_c)} · Max. {degres(auj.temp_max_c)}</div>
              </div>
            </div>

            <dl className="meteo-mesures">
              <div>
                <dt><Icone d={PLUIE} taille={16} />Pluie prévue</dt>
                <dd>{fmt(auj.pluie_mm, 1)} mm{auj.proba_pluie_pct != null && <small> · {auj.proba_pluie_pct} %</small>}</dd>
              </div>
              <div>
                <dt><Icone d={VENT} taille={16} />Vent</dt>
                <dd>{fmt(m.actuel.vent_kmh, 0)} km/h{auj.rafales_max_kmh != null && <small> · rafales {fmt(auj.rafales_max_kmh, 0)}</small>}</dd>
              </div>
              <div>
                <dt><Icone d={HUMIDITE} taille={16} />Humidité</dt>
                <dd>{m.actuel.humidite_pct ?? '—'} %</dd>
              </div>
              <div title="Évapotranspiration de référence (ET0) : eau perdue par évaporation et par les plantes. Sert à doser l'irrigation.">
                <dt><Icone nom="goutte" taille={16} />Besoin en eau (ET0)</dt>
                <dd>{fmt(auj.et0_mm, 1)} mm</dd>
              </div>
            </dl>

            <ol className="meteo-jours" aria-label="Prochains jours">
              {m.jours.slice(1, 4).map((j, i) => (
                <li key={j.date} title={j.description}>
                  <span className="meteo-jour">{jourSemaine(j.date, i + 1)}</span>
                  <Icone d={ICONES[j.icone] ?? ICONES.nuageux} taille={22} epaisseur={1.4} />
                  <span><b>{degres(j.temp_max_c)}</b> <small>{degres(j.temp_min_c)}</small></span>
                  <small>{j.pluie_mm ? `${fmt(j.pluie_mm, 1)} mm` : 'sec'}</small>
                </li>
              ))}
            </ol>
          </div>

          {alertes.map((a) => (
            <div key={a.jour + a.code} className="ligne-alerte">
              <span className="vignette petite ambre"><Icone nom="alerte" taille={18} /></span>
              <span><b>{a.jour}</b>{a.message}</span>
            </div>
          ))}

          <p className="meteo-source">
            Prévision au centre du gouvernorat, à titre indicatif · Source : Open-Meteo
            {m.mise_a_jour && ` · relevé de ${m.mise_a_jour.slice(11, 16)}`}
          </p>
        </>
      )}
    </section>
  )
}
