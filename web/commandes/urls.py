from django.urls import path

from . import views

urlpatterns = [
    path("", views.tableau_de_bord, name="tableau_de_bord"),
    path("prevision/", views.prevision, name="prevision"),
    path("commande/", views.bon_commande, name="bon_commande"),
    path("commande/export.csv", views.export_csv, name="export_csv"),
    path("historique/", views.historique, name="historique"),
    path("assistant/repondre/", views.assistant_repondre, name="assistant_repondre"),
    path("modele/", views.modele, name="modele"),
    path("hors-ligne/", views.hors_ligne, name="hors_ligne"),
    path("sw.js", views.service_worker, name="service_worker"),
]
