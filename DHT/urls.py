
from django.urls import path
from . import views
from . import api

urlpatterns = [
    # Tableau de bord
    path('', views.dashboard, name='dashboard'),

    # Statistiques
    path('statistiques/', views.statistiques, name='statistiques'),
    path('jour/<str:date_jour>/', views.detail_jour, name='detail_jour'),
    path('export-excel/', views.exporter_excel, name='exporter_excel'),

    # API du capteur
    path('api/get', api.Dlist, name='json'),
    path('api/post', api.Dhtviews.as_view(), name='post'),

    # Historique des incidents
    path('historique/', views.historique_incidents, name='historique_incidents'),
    path('historique/<int:incident_id>/', views.detail_incident, name='detail_incident'),

    # Acquittement ACK
    path('acquitter/', views.acquitter_incident, name='acquitter_incident'),

    # Ancienne route
    path('repondre-alerte/', views.repondre_alerte, name='repondre_alerte'),

    # Commande LED MQTT
    path('api/led/', views.api_led, name='api_led'),
    path(
    'verifier-rappel-email/',
    views.verifier_rappel_email,
    name='verifier_rappel_email'
    ),
]
