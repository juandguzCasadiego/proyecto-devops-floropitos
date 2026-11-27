"""Prueba de estres para la API de lista negra desplegada en Fargate.

Uso:
    pip install -r loadtest/requirements.txt
    $env:API_TOKEN = "<token vigente de Fargate>"
    locust -f loadtest/locustfile.py --host http://<DNS-del-balanceador>

Abre http://localhost:8089 para fijar usuarios y ritmo de subida, o usa --headless.
"""
import os
import random
import uuid

from locust import HttpUser, between, task

TOKEN = os.environ["API_TOKEN"]
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class ApiUser(HttpUser):
    wait_time = between(0.2, 1.0)

    def on_start(self):
        # Correos que este usuario ya agrego, para consultarlos despues
        self.agregados = []

    @task(4)
    def agregar_email(self):
        email = f"carga-{uuid.uuid4().hex[:12]}@ejemplo.com"
        payload = {
            "email": email,
            "app_uuid": str(uuid.uuid4()),
            "blocked_reason": "prueba de carga",
        }
        with self.client.post(
            "/blacklists", json=payload, headers=AUTH,
            name="POST /blacklists", catch_response=True,
        ) as response:
            if response.status_code == 201:
                self.agregados.append(email)
                response.success()
            else:
                response.failure(f"esperaba 201 y llego {response.status_code}")

    @task(6)
    def consultar_email(self):
        if self.agregados and random.random() < 0.7:
            email = random.choice(self.agregados)
        else:
            email = f"nadie-{uuid.uuid4().hex[:8]}@ejemplo.com"
        self.client.get(
            f"/blacklists/{email}", headers=AUTH,
            name="GET /blacklists/[email]",
        )

    @task(1)
    def health(self):
        self.client.get("/health", name="GET /health")

    # Las tres tareas siguientes generan errores esperados para alimentar
    # el analisis de errores y las alertas en New Relic.

    @task(1)
    def datos_invalidos(self):
        with self.client.post(
            "/blacklists", json={"email": "nope", "app_uuid": "123"}, headers=AUTH,
            name="POST /blacklists (400)", catch_response=True,
        ) as response:
            response.success() if response.status_code == 400 else response.failure(str(response.status_code))

    @task(1)
    def sin_token(self):
        with self.client.post(
            "/blacklists", json={"email": "a@b.com", "app_uuid": str(uuid.uuid4())},
            name="POST /blacklists (401)", catch_response=True,
        ) as response:
            response.success() if response.status_code == 401 else response.failure(str(response.status_code))

    @task(1)
    def duplicado(self):
        if not self.agregados:
            return
        payload = {"email": self.agregados[0], "app_uuid": str(uuid.uuid4())}
        with self.client.post(
            "/blacklists", json=payload, headers=AUTH,
            name="POST /blacklists (409)", catch_response=True,
        ) as response:
            response.success() if response.status_code == 409 else response.failure(str(response.status_code))
