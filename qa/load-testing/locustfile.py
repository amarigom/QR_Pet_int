import csv
import os
import random
from pathlib import Path
from locust import HttpUser, task, between

API_PREFIX = os.getenv("API_PREFIX", "/api/v1")

CSV_PATH = Path(__file__).parent / "data" / "qr_codes.csv"
with open(CSV_PATH, mode="r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    QR_CODES = [row["codigo"].strip() for row in reader if row.get("codigo")]


class PetQRScannerUser(HttpUser):
    wait_time = between(1, 3)

    @task(4)
    def scan_qr_and_send_gps(self):
        """Flujo real al escanear medalla: POST /api/v1/scans/process/{codigo} + PATCH location."""
        codigo = random.choice(QR_CODES)

        with self.client.post(
            f"{API_PREFIX}/scans/process/{codigo}",
            name="/api/v1/scans/process/[codigo_qr]",
            catch_response=True,
        ) as resp:
            if resp.status_code not in (200, 201):
                resp.failure(f"Error con {codigo}: HTTP {resp.status_code} - {resp.text}")
                return

            data = resp.json()
            scan_id = data.get("scan_id") or data.get("id") or (data.get("scan") or {}).get("id")

        if scan_id:
            gps_payload = {
                "latitud": round(-37.3217 + random.uniform(-0.02, 0.02), 6),
                "longitud": round(-59.1332 + random.uniform(-0.02, 0.02), 6),
            }
            self.client.patch(
                f"{API_PREFIX}/scans/{scan_id}/location",
                json=gps_payload,
                name="/api/v1/scans/[scan_id]/location",
            )

    @task(1)
    def scan_invalid_qr_404(self):
        """Flujo negativo (20% del tráfico): código QR inexistente."""
        with self.client.post(
            f"{API_PREFIX}/scans/process/QR-INEXISTENTE-QA-999",
            name="/api/v1/scans/process/[invalido-404]",
            catch_response=True,
        ) as resp:
            if resp.status_code == 404:
                resp.success()
            else:
                resp.failure(f"Se esperaba 404 y devolvió {resp.status_code}")
