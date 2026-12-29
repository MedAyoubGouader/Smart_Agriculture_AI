from rest_framework import serializers

from referentiels.models import Culture
from . import service


class CultureActiveField(serializers.SlugRelatedField):
    """La validation d'un code envoyé directement à l'API suit la même règle que le catalogue."""
    def get_queryset(self):
        return Culture.objects.filter(code__in=service.codes_actifs())
