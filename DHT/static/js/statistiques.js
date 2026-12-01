
document.addEventListener("DOMContentLoaded", function () {

    const canvas = document.getElementById("temperatureChart");
    const labelsElement = document.getElementById("labels-data");
    const temperaturesElement = document.getElementById("temperature-data");

    // Vérifier que les éléments existent
    if (!canvas || !labelsElement || !temperaturesElement) {
        return;
    }

    // Récupérer les données envoyées par Django
    const labels = JSON.parse(labelsElement.textContent);
    const temperatures = JSON.parse(temperaturesElement.textContent);

    if (labels.length === 0 || temperatures.length === 0) {
        return;
    }

    // Créer le graphique linéaire
    new Chart(canvas, {

        type: "line",

        data: {
            labels: labels,

            datasets: [{
                label: "Température (°C)",

                data: temperatures,

                borderColor: "#2563eb",
                backgroundColor: "rgba(37, 99, 235, 0.10)",

                borderWidth: 2,

                pointRadius: labels.length > 100 ? 0 : 3,
                pointHoverRadius: 6,

                pointBackgroundColor: "#2563eb",
                pointBorderColor: "#ffffff",
                pointBorderWidth: 2,

                fill: true,

                tension: 0.25
            }]
        },

        options: {

            responsive: true,
            maintainAspectRatio: false,

            interaction: {
                mode: "nearest",
                intersect: false
            },

            plugins: {

                legend: {
                    display: false
                },

                tooltip: {
                    enabled: true,

                    callbacks: {
                        title: function (context) {
                            return context[0].label;
                        },

                        label: function (context) {
                            return "Température : " +
                                context.parsed.y + " °C";
                        }
                    }
                }
            },

            scales: {

                x: {
                    title: {
                        display: true,
                        text: "Date et heure"
                    },

                    ticks: {
                        autoSkip: true,
                        maxTicksLimit: 12,
                        maxRotation: 60,
                        minRotation: 30
                    },

                    grid: {
                        display: false
                    }
                },

                y: {
                    title: {
                        display: true,
                        text: "Température (°C)"
                    },

                    ticks: {
                        callback: function (value) {
                            return value + " °C";
                        }
                    },

                    beginAtZero: false
                }
            }
        }
    });

});
