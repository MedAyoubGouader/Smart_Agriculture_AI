"""Tests de l'assistant avec un faux client : aucun appel réseau, aucun coût.

Vérifie : boucle d'outils, données transmises (rien de personnel), propositions à confirmer (le planning ne
change qu'à l'acceptation), historique renvoyé à l'identique, erreurs du service, droits.
"""

import copy
import json
from datetime import date, timedelta
from io import StringIO
from types import SimpleNamespace
from unittest import mock

import anthropic
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from unittest.mock import patch

from comptes.models import Utilisateur
from donnees.models import RendementHistorique
from exploitations.models import Exploitation
from planning.models import Tache
from prediction.models import Prediction
from prediction.selection import MESSAGE_HISTORIQUE
from referentiels.models import Culture, Gouvernorat, SaisonAgricole

from .models import Conversation, Message, Proposition
from .outils import etat_campagnes


def texte(t):
    return {"type": "text", "text": t}


def outil(nom, entree, ident="toolu_1"):
    return {"type": "tool_use", "id": ident, "name": nom, "input": entree}


def reponse(*blocs, arret="end_turn"):
    usage = SimpleNamespace(input_tokens=100, output_tokens=20, cache_read_input_tokens=50, cache_creation_input_tokens=0)
    return SimpleNamespace(content=list(blocs), stop_reason=arret, usage=usage)


class FauxClient:
    """Renvoie les réponses prévues dans l'ordre et garde une copie de chaque requête."""

    def __init__(self, *reponses):
        self.reponses = list(reponses)
        self.appels = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **requete):
        self.appels.append(copy.deepcopy(requete))
        r = self.reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@override_settings(ANTHROPIC_API_KEY="cle-test", ASSISTANT_MODELE="modele-test", ASSISTANT_EFFORT="low")
@patch("prediction.service.codes_actifs", new=lambda: ["ble_dur","orge","pomme"])
class AssistantTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=StringIO())
        cls.amine = Utilisateur.objects.create_user("amine", "amine.secret@example.com", "Champ!Violet_7294", first_name="Amine")
        cls.salma = Utilisateur.objects.create_user("salma", "salma@example.com", "Champ!Violet_7294")
        beja = Gouvernorat.objects.get(pcode="TN21")
        cls.ferme = Exploitation.objects.create(
            proprietaire=cls.amine, nom="Domaine Ben Amine", superficie_ha=5, gouvernorat=beja,
            culture=Culture.objects.get(code="ble_dur"),
        )
        cls.vergers = Exploitation.objects.create(
            proprietaire=cls.amine, nom="Vergers", superficie_ha=2, gouvernorat=Gouvernorat.objects.get(pcode="TN42"),
            culture=Culture.objects.get(code="pomme"),
        )
        cls.ferme_salma = Exploitation.objects.create(
            proprietaire=cls.salma, nom="Ferme Salma", superficie_ha=3, gouvernorat=beja, culture=Culture.objects.get(code="orge"),
        )
        cls.demain = (timezone.localdate() + timedelta(days=1)).isoformat()

    def setUp(self):
        self.client.force_authenticate(self.amine)
        self.conversation = Conversation.objects.create(utilisateur=self.amine)
        self.url = reverse("assistant:messages", args=[self.conversation.pk])

    def poser(self, faux, question="Que dois-je faire cette semaine ?", url=None):
        with mock.patch("assistant.moteur.client", return_value=faux):
            return self.client.post(url or self.url, {"texte": question}, format="json")

    def resultats_outils(self, appel):
        """tool_result du dernier message utilisateur d'une requête."""
        return [b for b in appel["messages"][-1]["content"] if b["type"] == "tool_result"]

    # ---- Conversation simple ---------------------------------------------------------------------------
    def test_question_reponse(self):
        faux = FauxClient(reponse(texte("Bonjour ! Contrôlez la levée de votre blé.")))
        r = self.poser(faux)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual([m["role"] for m in r.data["messages"]], ["user", "assistant"])
        self.assertEqual(r.data["messages"][1]["texte"], "Bonjour ! Contrôlez la levée de votre blé.")
        self.assertEqual(r.data["titre"], "Que dois-je faire cette semaine ?")
        appel = faux.appels[0]
        self.assertEqual((appel["model"], appel["output_config"]), ("modele-test", {"effort": "low"}))
        self.assertEqual({o["name"] for o in appel["tools"]}, {
            "lister_exploitations", "historique_rendements", "meteo", "lister_taches", "proposer_plan", "proposer_modifications",
        })
        self.assertTrue(all(o["strict"] for o in appel["tools"]))
        contexte = appel["messages"][0]["content"][0]["text"]
        self.assertIn(timezone.localdate().isoformat(), contexte)
        self.assertIn("Campagne agricole en cours", contexte)
        m = Message.objects.get(role="assistant")
        self.assertEqual((m.jetons_entree, m.jetons_sortie), (150, 20))

    def test_question_vide_ou_trop_longue(self):
        self.assertEqual(self.client.post(self.url, {"texte": "   "}, format="json").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.post(self.url, {"texte": "x" * 2001}, format="json").status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(ANTHROPIC_API_KEY="")
    def test_non_configure(self):
        r = self.poser(FauxClient())
        self.assertEqual(r.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertFalse(Message.objects.exists())

    def test_service_injoignable_rien_enregistre(self):
        erreur = anthropic.APIConnectionError(request=mock.Mock())
        faux = FauxClient(reponse(outil("proposer_plan", {
            "exploitation": self.ferme.pk, "resume": "Plan", "remplacer": False,
            "taches": [{"titre": "Désherber", "type": "desherbage", "date": self.demain, "explication": "", "priorite": "normale"}],
        }), arret="tool_use"), erreur)
        with self.assertLogs("assistant.moteur", "WARNING"):
            r = self.poser(faux)
        self.assertEqual(r.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        # Transaction annulée : ni message, ni proposition créée pendant le tour.
        self.assertFalse(Message.objects.exists())
        self.assertFalse(Proposition.objects.exists())

    # ---- Outils et données transmises ------------------------------------------------------------------
    def test_outil_exploitations_sans_donnees_personnelles(self):
        faux = FauxClient(reponse(outil("lister_exploitations", {}), arret="tool_use"), reponse(texte("Voici.")))
        self.poser(faux)
        self.assertEqual(len(faux.appels), 2)
        [resultat] = self.resultats_outils(faux.appels[1])
        donnees = json.loads(resultat["content"])
        par_culture = {e["code_culture"]: e for e in donnees["exploitations"]}
        self.assertEqual(par_culture["ble_dur"]["pcode"], "TN21")
        self.assertEqual(par_culture["ble_dur"]["superficie_ha"], 5.0)
        # Culture sans modèle : aucune prévision chiffrée, le message commun.
        self.assertEqual(par_culture["pomme"]["prevision"], {"disponible": False, "motif": MESSAGE_HISTORIQUE})
        envoye = json.dumps(faux.appels, ensure_ascii=False)
        for prive in ("Domaine Ben Amine", "Vergers", "amine.secret@example.com", "Amine", "Ferme Salma"):
            self.assertNotIn(prive, envoye)

    def test_campagne_des_previsions(self):
        # Le 28/12/2026, la campagne en cours est 2026-2027 : des prévisions 2025-2026 sont « la dernière disponible ».
        etat = etat_campagnes(date(2026, 12, 28), "2025-2026")
        self.assertEqual(etat["campagne_en_cours"], "2026-2027")
        self.assertIn("dernière prévision disponible", etat["note_previsions"])
        self.assertNotIn("note_previsions", etat_campagnes(date(2026, 6, 1), "2025-2026"))
        self.assertNotIn("note_previsions", etat_campagnes(date(2026, 12, 28), None))

    def test_historique_avec_estimations_a_part(self):
        ble, beja = Culture.objects.get(code="ble_dur"), Gouvernorat.objects.get(pcode="TN21")
        passee, prevue = SaisonAgricole.objects.get_or_create(
            libelle="2023-2024", defaults={"date_debut": date(2023, 9, 1), "date_fin": date(2024, 8, 31)}
        )[0], SaisonAgricole.objects.get_or_create(
            libelle="2025-2026", defaults={"date_debut": date(2025, 9, 1), "date_fin": date(2026, 8, 31)}
        )[0]
        RendementHistorique.objects.create(culture=ble, gouvernorat=beja, annee=2020,
                                           campagne=SaisonAgricole.objects.get_or_create(
                                               libelle="2019-2020",
                                               defaults={"date_debut": date(2019, 9, 1), "date_fin": date(2020, 8, 31)})[0],
                                           rendement_t_ha=2.1, superficie_ha=100, production_t=210, source="test")
        for campagne, valeur in ((passee, 1.8), (prevue, 2.4)):
            Prediction.objects.create(culture=ble, gouvernorat=beja, campagne=campagne, rendement_predit_t_ha=valeur,
                                      borne_basse_t_ha=valeur - 0.5, borne_haute_t_ha=valeur + 0.5,
                                      classe="intermediaire", niveau="regional", version_modele="v_test")
        faux = FauxClient(
            reponse(outil("historique_rendements", {"culture": "ble_dur", "pcode": "TN21"}, "t1"), arret="tool_use"),
            reponse(texte("En 2024, le modèle estime 1,8 t/ha.")),
        )
        self.poser(faux)
        resultat = json.loads(self.resultats_outils(faux.appels[1])[0]["content"])
        self.assertEqual(resultat["dernieres_annees"], [{"annee_recolte": 2020, "rendement_t_ha": 2.1}])
        # Seulement la campagne passée sans chiffre officiel, jamais la prévision de la campagne à venir.
        self.assertEqual(resultat["estimations_modele_sans_chiffre_officiel"],
                         [{"annee_recolte": 2024, "rendement_estime_t_ha": 1.8, "intervalle_t_ha": [1.3, 2.3]}])
        self.assertIn("jamais comme un rendement observé", resultat["note_estimations"])

    def test_outil_meteo_et_taches(self):
        Tache.objects.create(exploitation=self.ferme, titre="Semer", type="semis", date=self.demain)
        Tache.objects.create(exploitation=self.ferme_salma, titre="Tâche de Salma", date=self.demain)
        meteo = {"actuel": {"temperature_c": 12}, "source": "Open-Meteo (prévision)", "jours": [{
            "date": self.demain, "description": "Pluie", "temp_min_c": 5, "temp_max_c": 14, "pluie_mm": 22,
            "proba_pluie_pct": 90, "vent_max_kmh": 20, "rafales_max_kmh": 40, "et0_mm": 1.1, "icone": "pluie",
            "alertes": [{"code": "forte_pluie", "message": "Fortes pluies prévues"}],
        }]}
        faux = FauxClient(
            reponse(outil("meteo", {"pcode": "TN21"}, "t1"), outil("lister_taches", {"exploitation": None, "inclure_faites": False}, "t2"), arret="tool_use"),
            reponse(texte("Reportez le traitement.")),
        )
        with mock.patch("assistant.outils.meteo_gouvernorat", return_value=meteo):
            self.poser(faux)
        resultats = {r["tool_use_id"]: json.loads(r["content"]) for r in self.resultats_outils(faux.appels[1])}
        self.assertEqual(resultats["t1"]["jours"][0]["alertes"], ["Fortes pluies prévues"])
        self.assertEqual([t["titre"] for t in resultats["t2"]["taches"]], ["Semer"])  # pas celle de Salma

    def test_outil_errone_renvoye_au_modele(self):
        faux = FauxClient(
            reponse(outil("lister_taches", {"exploitation": self.ferme_salma.pk, "inclure_faites": True}, "t1"),
                    outil("supprimer_tout", {}, "t2"), arret="tool_use"),
            reponse(texte("D'accord.")),
        )
        self.poser(faux)
        r1, r2 = self.resultats_outils(faux.appels[1])
        self.assertTrue(r1["is_error"] and "introuvable" in r1["content"])
        self.assertTrue(r2["is_error"] and "inconnu" in r2["content"])

    # ---- Propositions -----------------------------------------------------------------------------------
    def plan(self, **autres):
        return {
            "exploitation": self.ferme.pk, "resume": "Plan pour votre blé dur.", "remplacer": False,
            "taches": [
                {"titre": "Désherber", "type": "desherbage", "date": self.demain, "explication": "Stade 3 feuilles.", "priorite": "haute"},
                {"titre": "Apport d'azote", "type": "fertilisation", "date": self.demain, "explication": "", "priorite": "normale"},
            ],
            **autres,
        }

    def test_plan_propose_puis_accepte(self):
        faux = FauxClient(reponse(outil("proposer_plan", self.plan()), arret="tool_use"), reponse(texte("Je vous propose ce plan.")))
        r = self.poser(faux, "Fais-moi un plan pour mon blé")
        [proposition] = r.data["messages"][1]["propositions"]
        self.assertEqual((proposition["statut"], proposition["exploitation_nom"]), ("en_attente", "Domaine Ben Amine"))
        self.assertEqual(len(proposition["contenu"]["taches"]), 2)
        self.assertFalse(Tache.objects.exists())  # rien n'est ajouté avant l'accord

        decision = reverse("assistant:decision", args=[proposition["id"], "accepter"])
        r = self.client.post(decision, {"retenues": [1]}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["statut"], "acceptee")
        self.assertEqual(list(Tache.objects.values_list("titre", "source")), [("Apport d'azote", "assistant")])
        self.assertEqual(self.client.post(decision, {}, format="json").status_code, status.HTTP_400_BAD_REQUEST)

        # La décision est signalée au modèle au tour suivant, une seule fois.
        faux = FauxClient(reponse(texte("Parfait.")), reponse(texte("Oui.")))
        self.poser(faux, "Merci")
        self.assertIn(f"proposition n°{proposition['id']} a été acceptée", faux.appels[0]["messages"][-1]["content"][0]["text"])
        self.poser(faux, "Autre chose")
        self.assertNotIn("a été acceptée", faux.appels[1]["messages"][-1]["content"][0]["text"])

    def test_plan_refuse(self):
        faux = FauxClient(reponse(outil("proposer_plan", self.plan()), arret="tool_use"), reponse(texte("Voici.")))
        self.poser(faux)
        p = Proposition.objects.get()
        r = self.client.post(reverse("assistant:decision", args=[p.pk, "refuser"]))
        self.assertEqual(r.data["statut"], "refusee")
        self.assertFalse(Tache.objects.exists())
        self.assertEqual(self.client.post(reverse("assistant:decision", args=[p.pk, "effacer"])).status_code, status.HTTP_404_NOT_FOUND)

    def test_plan_invalide(self):
        hier = (timezone.localdate() - timedelta(days=1)).isoformat()
        mauvais = self.plan()
        mauvais["taches"][0]["date"] = hier
        faux = FauxClient(
            reponse(outil("proposer_plan", mauvais, "t1"), outil("proposer_plan", self.plan(exploitation=self.ferme_salma.pk), "t2"), arret="tool_use"),
            reponse(texte("Je corrige.")),
        )
        self.poser(faux)
        r1, r2 = self.resultats_outils(faux.appels[1])
        self.assertTrue(r1["is_error"] and "aujourd'hui" in r1["content"])
        self.assertTrue(r2["is_error"] and "introuvable" in r2["content"])
        self.assertFalse(Proposition.objects.exists())

    def test_modifications(self):
        a = Tache.objects.create(exploitation=self.ferme, titre="Semer", date=self.demain)
        b = Tache.objects.create(exploitation=self.ferme, titre="Traiter", type="traitement", date=self.demain)
        c = Tache.objects.create(exploitation=self.vergers, titre="Tailler", type="taille", date=self.demain)
        dans_une_semaine = (timezone.localdate() + timedelta(days=7)).isoformat()
        vide = {"titre": None, "type": None, "date": None, "priorite": None, "explication": None}
        changements = [
            {**vide, "tache": a.pk, "action": "modifier", "date": dans_une_semaine},
            {**vide, "tache": b.pk, "action": "supprimer"},
            {**vide, "tache": c.pk, "action": "marquer_faite"},
        ]
        faux = FauxClient(reponse(outil("proposer_modifications", {"resume": "Pluie prévue", "changements": changements}), arret="tool_use"),
                          reponse(texte("Je vous propose de décaler.")))
        self.poser(faux)
        p = Proposition.objects.get()
        self.assertIsNone(p.exploitation)  # deux exploitations touchées
        self.assertEqual(Tache.objects.count(), 3)  # rien d'appliqué
        self.client.post(reverse("assistant:decision", args=[p.pk, "accepter"]), {}, format="json")
        a.refresh_from_db()
        c.refresh_from_db()
        self.assertEqual(a.date.isoformat(), dans_une_semaine)
        self.assertFalse(Tache.objects.filter(pk=b.pk).exists())
        self.assertTrue(c.faite)

    def test_modification_tache_d_un_autre(self):
        autre = Tache.objects.create(exploitation=self.ferme_salma, titre="X", date=self.demain)
        vide = {"titre": None, "type": None, "date": None, "priorite": None, "explication": None}
        faux = FauxClient(reponse(outil("proposer_modifications", {"resume": "", "changements": [{**vide, "tache": autre.pk, "action": "supprimer"}]}), arret="tool_use"),
                          reponse(texte("Ok.")))
        self.poser(faux)
        self.assertTrue(self.resultats_outils(faux.appels[1])[0]["is_error"])
        self.assertTrue(Tache.objects.filter(pk=autre.pk).exists())

    # ---- Historique et fins de tour ---------------------------------------------------------------------
    def test_historique_renvoye_a_l_identique(self):
        faux = FauxClient(
            reponse({"type": "thinking", "thinking": "", "signature": "sig"}, outil("lister_exploitations", {}), arret="tool_use"),
            reponse(texte("Réponse 1")),
            reponse(texte("Réponse 2")),
        )
        self.poser(faux, "Question 1")
        self.poser(faux, "Question 2")
        premier_tour = faux.appels[1]["messages"] + [{"role": "assistant", "content": [texte("Réponse 1")]}]
        self.assertEqual(faux.appels[2]["messages"][:len(premier_tour)], premier_tour)  # ajout seulement
        self.assertEqual(faux.appels[2]["messages"][1]["content"][0], {"type": "thinking", "thinking": "", "signature": "sig"})
        # Après un changement de prompt, les anciens blocs de réflexion sont écartés par l'API au lieu d'une erreur 400.
        self.assertEqual(faux.appels[2]["thinking"]["block_binding"], {"prefix_mismatch_behavior": "drop_block"})
        self.assertIn("thinking-binding-controls-2026-08-01", faux.appels[2]["betas"])
        self.assertEqual(faux.appels[2]["system"], faux.appels[0]["system"])  # instruction système stable

    def test_refus_et_reponse_coupee(self):
        faux = FauxClient(reponse(arret="refusal"))
        r = self.poser(faux)
        self.assertIn("Je ne peux pas répondre", r.data["messages"][1]["texte"])
        faux = FauxClient(reponse(outil("lister_exploitations", {}), arret="max_tokens"), reponse(texte("Ok.")))
        r = self.poser(faux, "Encore")
        self.assertIn("interrompue", r.data["messages"][1]["texte"])
        # L'appel d'outil coupé n'est pas rejoué : l'historique reste valide.
        self.poser(faux, "Et maintenant ?")
        rejoue = json.dumps(faux.appels[-1]["messages"])
        self.assertNotIn("tool_use", rejoue)

    # ---- Droits -----------------------------------------------------------------------------------------
    def test_droits(self):
        de_salma = Conversation.objects.create(utilisateur=self.salma, titre="Salma")
        p = Proposition.objects.create(conversation=de_salma, exploitation=self.ferme_salma, type="plan", contenu={"taches": []})
        self.assertEqual([c["id"] for c in self.client.get(reverse("assistant:conversations")).data], [self.conversation.pk])
        self.assertEqual(self.client.get(reverse("assistant:conversation", args=[de_salma.pk])).status_code, status.HTTP_404_NOT_FOUND)
        r = self.poser(FauxClient(), url=reverse("assistant:messages", args=[de_salma.pk]))
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.post(reverse("assistant:decision", args=[p.pk, "accepter"])).status_code, status.HTTP_404_NOT_FOUND)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(reverse("assistant:conversations")).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_creation_detail_suppression(self):
        r = self.client.post(reverse("assistant:conversations"), {"exploitation": self.ferme.pk}, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        url = reverse("assistant:conversation", args=[r.data["id"]])
        faux = FauxClient(reponse(texte("Bonjour.")))
        self.poser(faux, "Plan ?", url=reverse("assistant:messages", args=[r.data["id"]]))
        self.assertIn(f"exploitation n°{self.ferme.pk}", faux.appels[0]["messages"][0]["content"][0]["text"])
        detail = self.client.get(url).data
        self.assertEqual((detail["nombre_messages"], [m["role"] for m in detail["messages"]]), (2, ["user", "assistant"]))
        self.assertNotIn("echanges", detail["messages"][0])  # les échanges techniques restent sur le serveur
        r = self.client.post(reverse("assistant:conversations"), {"exploitation": self.ferme_salma.pk}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_204_NO_CONTENT)
