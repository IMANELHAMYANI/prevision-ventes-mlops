from django.contrib import admin

from .models import Consultation, ReponseConservee


@admin.register(Consultation)
class ConsultationAdmin(admin.ModelAdmin):
    list_display = ("date", "type", "magasin", "rayon", "semaine", "reussie", "hors_ligne", "version_modele")
    list_filter = ("type", "reussie", "hors_ligne", "version_modele")
    search_fields = ("rayon", "id_requete", "message")


@admin.register(ReponseConservee)
class ReponseConserveeAdmin(admin.ModelAdmin):
    list_display = ("cle", "date")
