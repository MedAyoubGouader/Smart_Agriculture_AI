// Tracés SVG de l'espace connecté (maquette « App »).
const BLE = 'M12 21V7M12 7c-1.6-.8-2.5-2.4-2.5-4 1.6.8 2.5 2.4 2.5 4zM12 7c1.6-.8 2.5-2.4 2.5-4-1.6.8-2.5 2.4-2.5 4zM12 12c-2-.6-3.5-2-3.5-4.2 2 .6 3.5 2 3.5 4.2zM12 12c2-.6 3.5-2 3.5-4.2-2 .6-3.5 2-3.5 4.2zM12 17c-2-.6-3.5-2-3.5-4.2 2 .6 3.5 2 3.5 4.2zM12 17c2-.6 3.5-2 3.5-4.2-2 .6-3.5 2-3.5 4.2z'
const OLIVIER = 'M4 20C8 16 12 11 20 4M8.5 15.5C6.5 15.5 4.8 14.5 4 12.5c2-.7 3.8.3 4.5 3zM13.5 10.5c0-2 .9-3.8 2.9-4.6.8 2-.2 3.8-2.9 4.6zM14 16a2.3 2.3 0 1 0 4.6 0 2.3 2.3 0 1 0-4.6 0z'
const AGRUMES = 'M5 14a7 7 0 1 0 14 0 7 7 0 1 0-14 0zM12 7c0-2 1.2-4 4-4 0 2-1.2 4-4 4zM12 10.5v7M8.5 14h7'
const TOMATE = 'M5 14.5a7 6.5 0 1 0 14 0 7 6.5 0 1 0-14 0zM12 8V4M9 8.5l3-2 3 2'
const POMME_DE_TERRE = 'M7 18c-3-2-3.5-7 0-10s9.5-3.5 11.5.5.5 9-3.5 11S9.5 20 7 18zM10 11h.01M14.5 13.5h.01M11.5 16h.01'
const PALMIER = 'M12 21V9M12 9C9 6 6 6 4 7M12 9c3-3 6-3 8-2M12 9c-2-3-2-5-1-6M12 9c2-3 2-5 1-6M12 9c-4 0-6 2-7 4M12 9c4 0 6 2 7 4'
const POUSSE = 'M12 21v-9M12 12C12 8 9 5 4 5c0 4 3 7 8 7zM12 14c0-4 3-6 8-6 0 4-3 6-8 6z'
const ARBRE = 'M12 21v-6M7 15a5 5 0 1 1 1.2-9.8A4.5 4.5 0 0 1 16.8 6 4.5 4.5 0 0 1 17 15z'

export const TRACES = {
  tableau: 'M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z',
  carte: 'M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2zM9 4v14M15 6v14',
  ferme: 'M3 20h18M5 20V10l7-5 7 5v10M10 20v-5h4v5',
  courbe: 'M4 19h16M6 15l4-4 3 3 5-6M15 8h3v3',
  comparer: 'M12 3v18M4 6h5v12H4zM15 6h5v12h-5z',
  calendrier: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4',
  profil: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c1-4 4-6 8-6s7 2 8 6',
  groupe: 'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c.8-3.5 3.3-5.5 6.5-5.5s5.7 2 6.5 5.5M16 4.3a3.5 3.5 0 0 1 0 6.4M18 14.8c1.9.7 3.1 2.5 3.5 5.2',
  bouclier: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4',
  recherche: 'M11 17.5a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM20 20l-4.2-4.2',
  surface: 'M4 4h16v16H4zM4 12h16M12 4v16',
  plus: 'M12 5v14M5 12h14',
  croix: 'M6 6l12 12M18 6L6 18',
  crayon: 'M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4',
  goutte: 'M12 3.5s6 6.6 6 10.5a6 6 0 01-12 0c0-3.9 6-10.5 6-10.5z',
  alerte: 'M12 4l9 16H3zM12 10v4M12 17h.01',
  coche: 'M5 12.5l4.5 4.5L19 7',
  sortie: 'M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10',
  info: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v5M12 8h.01',
  etincelle: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z',
  horloge: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2',
  corbeille: 'M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3',
  envoyer: 'M4 12l16-8-6 16-3-7zM11 13l9-9',
  agrandir: 'M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7',
}

// Icône d'une culture : propre à la culture si la maquette en a une, sinon celle de sa catégorie.
const PAR_CULTURE = {
  ble_dur: BLE, ble_tendre: BLE, orge: BLE + 'M9.5 3L8.5 1M14.5 3l1-2', olivier: OLIVIER, agrumes: AGRUMES,
  tomate: TOMATE, pomme_de_terre_saison: POMME_DE_TERRE, pomme_de_terre_arriere_saison: POMME_DE_TERRE, dattes: PALMIER,
}
const PAR_CATEGORIE = {
  cereales: BLE, maraichage: TOMATE, arboriculture_fruitiere: ARBRE, agrumes: AGRUMES, olivier: OLIVIER,
  palmier_dattier: PALMIER, legumineuses: POUSSE, fourrages: POUSSE, cultures_industrielles: POUSSE,
}
export const traceCulture = (code, categorie) => PAR_CULTURE[code] ?? PAR_CATEGORIE[categorie] ?? POUSSE
