import { fmt } from '../carte/donneesDemo.js'

export { fmt }
export const fmtHa = (v) => fmt(v, v % 1 ? 1 : 0)
export const fmtT = (v) => fmt(v, 0)
export const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? 's' : ''}`

const relatif = new Intl.RelativeTimeFormat('fr', { numeric: 'auto' })
// « à l'instant », « il y a 5 minutes », « hier »…
export function depuis(dateIso) {
  const secondes = (new Date(dateIso) - Date.now()) / 1000
  const pas = [[60, 'second'], [3600, 'minute'], [86400, 'hour'], [604800, 'day'], [2629800, 'week'], [31557600, 'month']]
  if (Math.abs(secondes) < 60) return "à l'instant"
  for (let i = 1; i < pas.length; i++) {
    if (Math.abs(secondes) < pas[i][0]) return relatif.format(Math.round(secondes / pas[i - 1][0]), pas[i][1])
  }
  return relatif.format(Math.round(secondes / 31557600), 'year')
}

// « semaine du 30 novembre au 6 décembre »
export function semaineEnCours(date = new Date()) {
  const lundi = new Date(date)
  lundi.setDate(date.getDate() - ((date.getDay() + 6) % 7))
  const dimanche = new Date(lundi)
  dimanche.setDate(lundi.getDate() + 6)
  const jour = (d) => d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })
  return `semaine du ${jour(lundi)} au ${jour(dimanche)}`
}
