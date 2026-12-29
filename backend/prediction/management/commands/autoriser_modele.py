"""Le responsable ML approuve un fichier de confiance sans jamais l'exécuter."""
import hashlib
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Autorise un fichier .joblib de provenance vérifiée pour un code culture (ou cereales)."

    def add_arguments(self, parser):
        parser.add_argument("code")
        parser.add_argument("fichier", type=Path)

    def handle(self, code, fichier, **options):
        if not re.fullmatch("[a-z0-9_]{1,40}", code):
            raise CommandError("Code culture invalide.")
        if not fichier.is_file() or fichier.suffix.lower() != ".joblib" or not 0 < fichier.stat().st_size <= 32*1024**2:
            raise CommandError("Sélectionnez un fichier .joblib de 32 Mo maximum.")
        empreinte = hashlib.sha256(fichier.read_bytes()).hexdigest()
        dossier = Path(settings.MODELLING_DIR) / "modele/deployes/autorisations"
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / f"{code}-{empreinte}.ok").touch()
        self.stdout.write(f"Fichier autorisé pour {code}. Publication possible depuis Modèles et prédictions.")
