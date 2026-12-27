from django.contrib import admin

from .models import Conversation, Message, Proposition


class MessageInline(admin.TabularInline):
    model = Message
    fields = ("role", "texte", "jetons_entree", "jetons_sortie", "date_creation")
    readonly_fields = fields
    extra = 0
    can_delete = False


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("__str__", "utilisateur", "exploitation", "date_modification")
    search_fields = ("titre", "utilisateur__username")
    list_select_related = ("utilisateur", "exploitation")
    inlines = [MessageInline]


@admin.register(Proposition)
class PropositionAdmin(admin.ModelAdmin):
    list_display = ("type", "exploitation", "statut", "date_creation", "date_decision")
    list_filter = ("type", "statut")
    list_select_related = ("exploitation",)
