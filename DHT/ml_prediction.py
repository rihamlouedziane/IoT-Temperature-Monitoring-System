# ==========================================
# PRÉDICTION DE TEMPÉRATURE AVEC RANDOM FOREST
# ==========================================

import joblib
from pathlib import Path
from django.conf import settings

# Charger le modèle
MODEL_PATH = Path(settings.BASE_DIR) / 'DHT' / 'ml_models' / 'cold_chain_rf_model.pkl'

model_data = joblib.load(MODEL_PATH)

model = model_data['model']
features = model_data['features']


def predict_temperature():

    from .models import Dht11

    # Récupérer les 16 dernières mesures
    readings = list(Dht11.objects.order_by('-dt')[:16])

    if len(readings) < 16:
        return None

    # Mesure actuelle
    current = readings[0]

    # Préparer les variables
    data = {
        'Temperature': current.temp,
        'Humidity': current.hum,
        'Hour': current.dt.hour,
        'Minute': current.dt.minute,
        'Day': current.dt.day,
        'DayOfWeek': current.dt.weekday(),
        'Temp_Lag_5': readings[5].temp,
        'Temp_Lag_10': readings[10].temp,
        'Temp_Lag_15': readings[15].temp,
    }

    # Respecter l'ordre des variables du modèle
    X = [[data[feature] for feature in features]]

    # Prédire la température dans 15 minutes
    prediction = model.predict(X)[0]

    return round(float(prediction), 2)