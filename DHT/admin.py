
from django.contrib import admin
from .models import Dht11, Operateur, Incident

admin.site.register(Dht11)
admin.site.register(Operateur)
admin.site.register(Incident)
