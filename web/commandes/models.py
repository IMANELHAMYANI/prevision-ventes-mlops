"""Historique des consultations et copie locale des dernieres reponses du service (mode hors ligne)."""
from django.db import models


class Consultation(models.Model):
    """Chaque demande faite au service de prevision, reussie ou non."""
    TYPES = [("magasin", "Bon de commande"), ("prevision", "Prévision"), ("scenario", "Prévision avec hypothèses"),
             ("assistant", "Assistant")]

    date = models.DateTimeField(auto_now_add=True)
    type = models.CharField(max_length=12, choices=TYPES)
    magasin = models.PositiveSmallIntegerField(null=True)
    rayon = models.CharField(max_length=40, blank=True)
    semaine = models.DateField(null=True)
    reussie = models.BooleanField(default=True)
    hors_ligne = models.BooleanField(default=False, help_text="reponse servie depuis la copie locale")
    version_modele = models.CharField(max_length=20, blank=True)
    id_requete = models.CharField(max_length=20, blank=True)
    message = models.CharField(max_length=300, blank=True)
    prevision = models.FloatField(null=True, blank=True)
    commande = models.FloatField(null=True, blank=True)
    hypotheses = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return f"{self.get_type_display()} magasin {self.magasin} {self.rayon} {self.semaine}"


class ReponseConservee(models.Model):
    """Derniere reponse reussie pour une meme demande : servie si le service ne repond plus."""
    cle = models.CharField(max_length=200, unique=True)
    contenu = models.JSONField()
    date = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.cle
