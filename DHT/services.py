
from .models import Incident


# ==========================================
# TRAITER UNE MESURE DU CAPTEUR
# ==========================================

def traiter_mesure(mesure):

    temperature = mesure.temp

    # Si la température est absente, ne rien faire
    if temperature is None:
        return

    # Chercher un incident encore ouvert
    incident = Incident.objects.filter(
        en_cours=True
    ).first()

    # ======================================
    # 1. TEMPERATURE ANORMALE
    # ======================================

    if temperature < 2 or temperature > 8:

        # Aucun incident ouvert : en créer un
        if incident is None:

            incident = Incident.objects.create(
                debut=mesure.dt,
                temperature_min=temperature,
                temperature_max=temperature
            )

        # Incident déjà ouvert : actualiser les températures
        else:

            incident.temperature_min = min(
                incident.temperature_min,
                temperature
            )

            incident.temperature_max = max(
                incident.temperature_max,
                temperature
            )

            incident.save()

    # ======================================
    # 2. TEMPERATURE NORMALE
    # ======================================

    else:

        # Fermer l'incident s'il existe
        if incident:

            incident.cloturer(mesure.dt)

    return incident
