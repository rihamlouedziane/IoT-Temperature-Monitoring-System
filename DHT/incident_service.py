
from .models import Incident, Operateur
from django.core.mail import send_mail
from django.conf import settings
import json
from urllib.request import Request, urlopen


def envoyer_email(operateur, incident):

    email = operateur.user.email

    if not email:
        print("Email absent pour", operateur.user.username)
        return

    sujet = f"Alerte IoT - Incident #{incident.id}"

    message = (
        f"Bonjour {operateur.user.username},\n\n"
        f"Un incident de température a été détecté.\n\n"
        f"Température minimale : {incident.temperature_min} °C\n"
        f"Température maximale : {incident.temperature_max} °C\n"
        f"Plage autorisée : 2 à 15 °C.\n\n"
        f"Veuillez intervenir."
    )

    send_mail(
        sujet,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [email],
        fail_silently=False
    )


def envoyer_telegram(operateur, incident):

    token = operateur.token_telegram or settings.TELEGRAM_BOT_TOKEN
    chat_id = operateur.chat_id_telegram

    if not token or not chat_id:
        print("Configuration Telegram absente pour", operateur.user.username)
        return

    message = (
        f"🚨 ALERTE TEMPÉRATURE\n\n"
        f"Incident #{incident.id}\n"
        f"Température minimale : {incident.temperature_min} °C\n"
        f"Température maximale : {incident.temperature_max} °C\n"
        f"Plage autorisée : 2 à 15 °C"
    )

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    data = {
        "chat_id": chat_id,
        "text": message
    }

    request = Request(
        url,
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )

    with urlopen(request, timeout=15) as response:
        print("Telegram envoyé :", response.status)


def notifier_operateurs(incident):

    operateurs = Operateur.objects.select_related("user").all()

    for operateur in operateurs:

        try:
            envoyer_email(operateur, incident)
        except Exception as e:
            print("Erreur email :", e)

        try:
            envoyer_telegram(operateur, incident)
        except Exception as e:
            print("Erreur Telegram :", e)


def traiter_mesure(mesure):

    temperature = mesure.temp

    if temperature is None:
        return

    incident = Incident.objects.filter(en_cours=True).first()

    # Température anormale
    if temperature < 2 or temperature > 15:

        if incident is None:

            incident = Incident.objects.create(
                debut=mesure.dt,
                temperature_min=temperature,
                temperature_max=temperature
            )

          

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

    # Température normale
    else:

        if incident:
            incident.cloturer(mesure.dt)

    return incident
