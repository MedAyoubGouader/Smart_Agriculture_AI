"""
Alignement des codes de culture sur ceux des fichiers du modèle (data/modelling/).

Les exploitations déjà saisies gardent leur culture : on renomme le code au lieu de recréer la ligne.
Sans effet sur une base vide (les cultures sont chargées ensuite par charger_referentiels).
"""

from django.db import migrations

RENOMMAGES = {
    "olivier": "olive_huile",
    "pecher": "peche",
    "pommier": "pomme",
    "pomme_de_terre_saison": "pomme_de_terre",
}
# Pomme de terre d'arrière-saison : regroupée avec la pomme de terre dans les fichiers actuels.
FUSIONS = {"pomme_de_terre_arriere_saison": "pomme_de_terre"}


def aligner(apps, schema_editor):
    Culture = apps.get_model("referentiels", "Culture")
    Exploitation = apps.get_model("exploitations", "Exploitation")
    for ancien, nouveau in RENOMMAGES.items():
        if not Culture.objects.filter(code=nouveau).exists():
            Culture.objects.filter(code=ancien).update(code=nouveau)
        else:
            FUSIONS.setdefault(ancien, nouveau)
    for ancien, nouveau in FUSIONS.items():
        ancienne = Culture.objects.filter(code=ancien).first()
        cible = Culture.objects.filter(code=nouveau).first()
        if ancienne and cible:
            Exploitation.objects.filter(culture=ancienne).update(culture=cible)
            ancienne.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("referentiels", "0001_initial"),
        ("exploitations", "0001_initial"),
    ]

    operations = [migrations.RunPython(aligner, migrations.RunPython.noop)]
