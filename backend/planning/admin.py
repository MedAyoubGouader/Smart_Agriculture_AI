from django.contrib import admin

from .models import Tache


@admin.register(Tache)
class TacheAdmin(admin.ModelAdmin):
    list_display = ("titre", "date", "type", "exploitation", "priorite", "faite", "source")
    list_filter = ("type", "faite", "source", "priorite")
    search_fields = ("titre", "exploitation__nom", "exploitation__proprietaire__username")
    list_select_related = ("exploitation",)
    date_hierarchy = "date"
