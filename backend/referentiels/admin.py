from django.contrib import admin

from .models import Categorie, Culture, Gouvernorat, SaisonAgricole


@admin.register(Gouvernorat)
class GouvernoratAdmin(admin.ModelAdmin):
    list_display = ("pcode", "nom", "nom_ar", "region")
    list_filter = ("region",)
    search_fields = ("pcode", "nom", "alias")


@admin.register(Categorie)
class CategorieAdmin(admin.ModelAdmin):
    list_display = ("code", "nom")
    search_fields = ("code", "nom")


@admin.register(Culture)
class CultureAdmin(admin.ModelAdmin):
    list_display = ("code", "nom", "categorie", "niveau", "ordre")
    list_filter = ("niveau", "categorie")
    search_fields = ("code", "nom")


@admin.register(SaisonAgricole)
class SaisonAgricoleAdmin(admin.ModelAdmin):
    list_display = ("libelle", "date_debut", "date_fin")
