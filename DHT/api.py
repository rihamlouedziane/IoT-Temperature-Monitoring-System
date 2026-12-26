
import logging

from django.db import transaction
from rest_framework.decorators import api_view
from rest_framework import generics
from rest_framework.response import Response

from .models import Dht11
from .serializers import DHT11serialize
from .services import traiter_mesure


logger = logging.getLogger(__name__)


@api_view(['GET'])
def Dlist(request):
    all_data = Dht11.objects.all()
    data = DHT11serialize(all_data, many=True).data
    return Response({'data': data})


class Dhtviews(generics.CreateAPIView):
    queryset = Dht11.objects.all()
    serializer_class = DHT11serialize

    @transaction.atomic
    def perform_create(self, serializer):
        mesure = serializer.save()

        incident = traiter_mesure(mesure)

        if incident:
            logger.info(
                f"Incident actif #{incident.id} "
                f"| Température : {mesure.temp} °C"
            )
        else:
            logger.info(
                f"Température normale : {mesure.temp} °C"
            )
