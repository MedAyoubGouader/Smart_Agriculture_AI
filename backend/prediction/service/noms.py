"""Nom de gouvernorat écrit en toutes lettres (« Béja », « Manubah »…) → pcode, via le nom et les alias du référentiel."""

import re
import unicodedata

from referentiels.models import Gouvernorat


def normaliser(nom):
    sans_accents = unicodedata.normalize("NFKD", str(nom or "")).encode("ascii", "ignore").decode()
    mot = re.sub(r"[^a-z0-9]", "", sans_accents.lower())
    return re.sub(r"^(le|la|el)(?=[a-z]{3})", "", mot)  # « Le Kef » = « Kef », « La Manouba » = « Manouba »


class Noms(dict):
    def get_pcode(self, nom):
        return self.get(normaliser(nom))


def pcode_par_nom():
    noms = Noms()
    for g in Gouvernorat.objects.only("pcode", "nom", "alias"):
        for nom in [g.nom, g.pcode, *g.alias.split(";")]:
            if nom.strip():
                noms.setdefault(normaliser(nom), g.pcode)
    return noms
