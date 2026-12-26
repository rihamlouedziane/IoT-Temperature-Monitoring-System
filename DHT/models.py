
from datetime import datetime, timedelta
from django.db import models
from django.conf import settings
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.conf import settings
from django.views.decorators.http import require_GET, require_POST
from django.contrib.auth.decorators import login_required
from django.contrib import messages

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from django.db import models
from django.conf import settings


class Dht11(models.Model):
    temp = models.FloatField(null=True)
    hum = models.FloatField(null=True)
    dt = models.DateTimeField(auto_now_add=True, null=True)

    def __str__(self):
        return f"{self.temp} °C - {self.dt}"


class Operateur(models.Model):

    class Role(models.TextChoices):
        TECH = "TECH", "Technical Fridge Manager"
        MANAGER = "MANAGER", "Fridge Manager"
        CEO = "CEO", "CEO"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        unique=True
    )

    telephone = models.CharField(max_length=25)
    token_telegram = models.CharField(max_length=200, blank=True)
    chat_id_telegram = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return self.user.username


class Incident(models.Model):
    debut = models.DateTimeField()
    fin = models.DateTimeField(null=True, blank=True)
    en_cours = models.BooleanField(default=True)

    temperature_min = models.FloatField()
    temperature_max = models.FloatField()

    ack1 = models.BooleanField(default=False)
    ack2 = models.BooleanField(default=False)
    ack3 = models.BooleanField(default=False)

    message1 = models.TextField(blank=True)
    message2 = models.TextField(blank=True)
    message3 = models.TextField(blank=True)

    duree = models.DurationField(null=True, blank=True)

    def cloturer(self, instant):
        if self.en_cours:
            self.fin = instant
            self.duree = instant - self.debut
            self.en_cours = False
            self.save()

    def __str__(self):
        return f"Incident #{self.id}"


import paho.mqtt.publish as publish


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
    }

    return render(request, 'dashboard.html', context)


# ==========================================
# 2. CALCUL DES PERIODES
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
# 3. STATISTIQUES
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
# 4. DETAIL D'UNE JOURNEE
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
# 5. EXPORT EXCEL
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
# 6. HISTORIQUE DES INCIDENTS
# ==========================================

@login_required
def historique_incidents(request):

    incidents = Incident.objects.order_by('-debut')

    return render(request, 'historique.html', {
        'incidents': incidents,
    })


# ==========================================
# 7. DETAIL D'UN INCIDENT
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
        temp__lte=8
    ).count()

    return render(request, 'detail_incident.html', {
        'incident': incident,
        'mesures_hors_plage': mesures_hors_plage,
    })



# ==========================================
# 8. ACQUITTEMENT ACK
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
# 9. ANCIENNE ROUTE DE REPONSE
# ==========================================

@login_required
def repondre_alerte(request):

    return HttpResponse(
        "Cette ancienne fonction sera remplacée "
        "par le système ACK du TP.",
        status=410
    )


# ==========================================
# 10. COMMANDE MQTT DE LA LED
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



class RappelEmail(models.Model):

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    incident = models.ForeignKey(
        Incident,
        on_delete=models.CASCADE
    )

    dernier_envoi = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('user', 'incident')

    def __str__(self):
        return f"Rappel {self.user.username} - Incident #{self.incident.id}"
