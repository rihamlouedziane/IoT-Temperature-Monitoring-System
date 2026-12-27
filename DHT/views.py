
from datetime import datetime, timedelta
import json
from urllib.request import Request, urlopen

from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.conf import settings
from django.views.decorators.http import require_GET, require_POST
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.mail import send_mail

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from .models import Dht11, Incident, Operateur, RappelEmail

import paho.mqtt.publish as publish

# Import du système de prédiction IA
from .ml_prediction import predict_temperature


# ==========================================
# 1. TABLEAU DE BORD
# ==========================================

@login_required
def dashboard(request):

    derniere_mesure = Dht11.objects.order_by('-dt').first()

    age = None

    if derniere_mesure and derniere_mesure.dt:
        difference = timezone.now() - derniere_mesure.dt
        age = max(0, int(difference.total_seconds()))

    # Prédiction de température dans 15 minutes
    prediction_temperature = None

    try:
        prediction_temperature = predict_temperature()
    except Exception as e:
        print("Erreur de prédiction IA :", e)

    incident_actif = Incident.objects.filter(
        en_cours=True
    ).order_by('-debut').first()

    incidents = Incident.objects.order_by('-debut')[:10]

    operateur = Operateur.objects.filter(
        user=request.user
    ).first()

    context = {
        'mesure': derniere_mesure,
        'age': age,
        'incident_actif': incident_actif,
        'incidents': incidents,
        'operateur': operateur,
        'prediction_temperature': prediction_temperature,
    }

    return render(request, 'dashboard.html', context)


# ==========================================
# 2. RAPPELS EMAIL ET TELEGRAM
# ==========================================

@login_required
@require_GET
def verifier_rappel_email(request):

    incident = Incident.objects.filter(
        en_cours=True
    ).order_by('-debut').first()

    if incident is None:
        return JsonResponse({
            "status": "aucun_incident"
        })

    rappel, created = RappelEmail.objects.get_or_create(
        user=request.user,
        incident=incident
    )

    maintenant = timezone.now()

    # Premier envoi immédiat, puis toutes les 5 minutes
    if (
        rappel.dernier_envoi is not None
        and maintenant - rappel.dernier_envoi < timedelta(minutes=5)
    ):
        return JsonResponse({
            "status": "attente"
        })

    message = (
        f"ALERTE TEMPERATURE - Incident #{incident.id}\n\n"
        f"Bonjour {request.user.username},\n\n"
        f"Un incident de température est toujours en cours.\n\n"
        f"Température minimale : {incident.temperature_min} °C\n"
        f"Température maximale : {incident.temperature_max} °C\n"
        f"Plage autorisée : 2 à 15 °C.\n\n"
        f"Veuillez intervenir."
    )

    email_envoye = False
    telegram_envoye = False
    erreurs = []

    # ======================================
    # ENVOI EMAIL A L'UTILISATEUR CONNECTE
    # ======================================

    email = request.user.email

    if email:
        try:
            send_mail(
                f"Alerte IoT - Incident #{incident.id}",
                message,
                settings.DEFAULT_FROM_EMAIL,
                [email],
                fail_silently=False
            )

            email_envoye = True
            print("Email envoyé à :", email)

        except Exception as e:
            erreurs.append(f"Email : {str(e)}")
            print("Erreur email :", e)

    # ======================================
    # ENVOI TELEGRAM AU CHAT ID GLOBAL
    # ======================================

    token = getattr(settings, "TELEGRAM_BOT_TOKEN", None)
    chat_id = getattr(settings, "TELEGRAM_CHAT_ID", None)

    if token and chat_id:
        try:
            url = f"https://api.telegram.org/bot{token}/sendMessage"

            donnees = {
                "chat_id": chat_id,
                "text": "🚨 " + message
            }

            requete = Request(
                url,
                data=json.dumps(donnees).encode("utf-8"),
                headers={
                    "Content-Type": "application/json"
                },
                method="POST"
            )

            with urlopen(requete, timeout=10) as reponse:
                resultat = json.loads(
                    reponse.read().decode("utf-8")
                )

            if resultat.get("ok"):
                telegram_envoye = True
                print("Message Telegram envoyé.")
            else:
                erreurs.append("Telegram : envoi refusé par l'API.")
                print("Erreur Telegram :", resultat)

        except Exception as e:
            erreurs.append(f"Telegram : {str(e)}")
            print("Erreur Telegram :", e)

    else:
        erreurs.append("Configuration Telegram absente.")

    # ======================================
    # ENREGISTRER LA DATE DU DERNIER ENVOI
    # ======================================

    if email_envoye or telegram_envoye:

        rappel.dernier_envoi = maintenant
        rappel.save(update_fields=['dernier_envoi'])

        return JsonResponse({
            "status": "envoye",
            "email": email_envoye,
            "telegram": telegram_envoye
        })

    if not email and not (token and chat_id):
        return JsonResponse({
            "status": "configuration_absente",
            "message": "Email et Telegram non configurés."
        })

    return JsonResponse({
        "status": "erreur",
        "details": erreurs
    }, status=500)


# ==========================================
# 3. CALCUL DES PERIODES
# ==========================================

def obtenir_periode(periode, date_selection):

    if periode == 'jour':
        debut = date_selection
        fin = debut + timedelta(days=1)

    elif periode == 'semaine':
        debut = date_selection - timedelta(
            days=date_selection.weekday()
        )
        fin = debut + timedelta(days=7)

    elif periode == 'mois':
        debut = date_selection.replace(day=1)

        if debut.month == 12:
            fin = debut.replace(
                year=debut.year + 1,
                month=1
            )
        else:
            fin = debut.replace(month=debut.month + 1)

    else:
        debut = date_selection.replace(month=1, day=1)
        fin = debut.replace(year=debut.year + 1)

    fuseau = timezone.get_current_timezone()

    debut_dt = timezone.make_aware(
        datetime.combine(debut, datetime.min.time()),
        fuseau
    )

    fin_dt = timezone.make_aware(
        datetime.combine(fin, datetime.min.time()),
        fuseau
    )

    return debut, fin, debut_dt, fin_dt


# ==========================================
# 4. STATISTIQUES
# ==========================================

@login_required
def statistiques(request):

    periode = request.GET.get('periode', 'jour')

    if periode not in ['jour', 'semaine', 'mois', 'annee']:
        periode = 'jour'

    date_texte = request.GET.get('date', '')

    try:
        date_selection = datetime.strptime(
            date_texte, '%Y-%m-%d'
        ).date()
    except (ValueError, TypeError):
        date_selection = timezone.localdate()

    debut, fin, debut_dt, fin_dt = obtenir_periode(
        periode, date_selection
    )

    mesures = Dht11.objects.filter(
        dt__gte=debut_dt,
        dt__lt=fin_dt,
        temp__isnull=False
    ).order_by('dt')

    labels = []
    temperatures = []

    for mesure in mesures:
        date_locale = timezone.localtime(mesure.dt)

        labels.append(
            date_locale.strftime('%d/%m/%Y %H:%M:%S')
        )

        temperatures.append(float(mesure.temp))

    return render(request, 'statistiques.html', {
        'periode': periode,
        'date_selection': date_selection.isoformat(),
        'labels': labels,
        'temperatures': temperatures,
        'nombre_mesures': mesures.count(),
    })


# ==========================================
# 5. DETAIL D'UNE JOURNEE
# ==========================================

@login_required
def detail_jour(request, date_jour):

    try:
        jour = datetime.strptime(
            date_jour, '%Y-%m-%d'
        ).date()
    except ValueError:
        return HttpResponse("Date invalide", status=400)

    debut, fin, debut_dt, fin_dt = obtenir_periode(
        'jour', jour
    )

    mesures = Dht11.objects.filter(
        dt__gte=debut_dt,
        dt__lt=fin_dt
    ).order_by('dt')

    return render(request, 'detail_jour.html', {
        'jour': jour,
        'mesures': mesures,
        'nombre_mesures': mesures.count()
    })


# ==========================================
# 6. EXPORT EXCEL
# ==========================================

@login_required
def exporter_excel(request):

    periode = request.GET.get('periode', 'jour')

    if periode not in ['jour', 'semaine', 'mois', 'annee']:
        periode = 'jour'

    date_texte = request.GET.get('date', '')

    try:
        date_selection = datetime.strptime(
            date_texte, '%Y-%m-%d'
        ).date()
    except (ValueError, TypeError):
        date_selection = timezone.localdate()

    debut, fin, debut_dt, fin_dt = obtenir_periode(
        periode, date_selection
    )

    mesures = Dht11.objects.filter(
        dt__gte=debut_dt,
        dt__lt=fin_dt
    ).order_by('dt')

    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "Mesures DHT11"

    feuille.append([
        "Date et heure",
        "Température (°C)",
        "Humidité (%)"
    ])

    for cellule in feuille[1]:
        cellule.font = Font(bold=True, color="FFFFFF")
        cellule.fill = PatternFill(
            start_color="0F172A",
            end_color="0F172A",
            fill_type="solid"
        )

    for mesure in mesures:
        date_locale = timezone.localtime(mesure.dt)

        feuille.append([
            date_locale.strftime('%d/%m/%Y %H:%M:%S'),
            mesure.temp,
            mesure.hum
        ])

    feuille.column_dimensions['A'].width = 25
    feuille.column_dimensions['B'].width = 22
    feuille.column_dimensions['C'].width = 20

    reponse = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )

    reponse['Content-Disposition'] = (
        f'attachment; filename="mesures_DHT11_{debut}.xlsx"'
    )

    classeur.save(reponse)

    return reponse


# ==========================================
# 7. HISTORIQUE DES INCIDENTS
# ==========================================

@login_required
def historique_incidents(request):

    incidents = Incident.objects.order_by('-debut')

    return render(request, 'historique.html', {
        'incidents': incidents,
    })


# ==========================================
# 8. DETAIL D'UN INCIDENT
# ==========================================

@login_required
def detail_incident(request, incident_id):

    incident = get_object_or_404(
        Incident,
        id=incident_id
    )

    fin_calcul = incident.fin or timezone.now()

    mesures_hors_plage = Dht11.objects.filter(
        dt__gte=incident.debut,
        dt__lte=fin_calcul,
        temp__isnull=False
    ).exclude(
        temp__gte=2,
        temp__lte=15
    ).count()

    return render(request, 'detail_incident.html', {
        'incident': incident,
        'mesures_hors_plage': mesures_hors_plage,
    })


# ==========================================
# 9. ACQUITTEMENT ACK
# ==========================================

@login_required
@require_POST
def acquitter_incident(request):

    incident = Incident.objects.filter(
        en_cours=True
    ).order_by('-debut').first()

    if incident is None:
        messages.error(request, "Aucun incident en cours.")
        return redirect('dashboard')

    operateur = Operateur.objects.filter(
        user=request.user
    ).first()

    if operateur is None:
        messages.error(
            request,
            "Votre compte n'est pas associé à un opérateur."
        )
        return redirect('dashboard')

    commentaire = request.POST.get(
        'commentaire', ''
    ).strip()

    if not commentaire:
        messages.error(
            request,
            "Veuillez écrire un commentaire."
        )
        return redirect('dashboard')

    correspondance = {
        'TECH': ('ack1', 'message1'),
        'MANAGER': ('ack2', 'message2'),
        'CEO': ('ack3', 'message3'),
    }

    champs = correspondance.get(operateur.role)

    if champs is None:
        messages.error(request, "Rôle non autorisé.")
        return redirect('dashboard')

    champ_ack, champ_message = champs

    if getattr(incident, champ_ack):
        messages.error(
            request,
            "Vous avez déjà acquitté cet incident."
        )
        return redirect('dashboard')

    setattr(incident, champ_ack, True)
    setattr(incident, champ_message, commentaire)

    incident.save()

    messages.success(
        request,
        "Votre acquittement a été enregistré."
    )

    return redirect('dashboard')


# ==========================================
# 10. ANCIENNE ROUTE DE REPONSE
# ==========================================

@login_required
def repondre_alerte(request):

    return HttpResponse(
        "Cette ancienne fonction sera remplacée "
        "par le système ACK du TP.",
        status=410
    )


# ==========================================
# 11. COMMANDE MQTT DE LA LED
# ==========================================

@login_required
@require_GET
def api_led(request):

    cmd = request.GET.get("cmd", "").upper()

    if cmd not in ["ON", "OFF"]:
        return JsonResponse({
            "status": "error",
            "message": "Commande invalide"
        }, status=400)

    try:
        device_id = "esp8266-001"

        topic = settings.MQTT_TOPIC_LED_FMT.format(
            device_id=device_id
        )

        publish.single(
            topic,
            payload=cmd,
            hostname=settings.MQTT_HOST,
            port=settings.MQTT_PORT
        )

        return JsonResponse({
            "status": "ok",
            "cmd": cmd
        })

    except Exception as e:
        return JsonResponse({
            "status": "error",
            "message": str(e)
        }, status=500)
