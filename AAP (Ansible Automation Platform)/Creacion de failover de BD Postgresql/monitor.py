#!/usr/bin/env python3

import socket
import time
import urllib.request
import urllib.error
import json
import logging
import subprocess

# Configuracion
TARGET_HOST = "192.168.90.11"
TARGET_PORT = 5432
TIMEOUT = 5
MAX_ATTEMPTS = 3
RETRY_INTERVAL = 10

# API de Ansible Automation Platform
AAP_URL = "https://192.168.90.13/api/controller/v2/workflow_job_templates/42/launch/"

AAP_TOKEN = "API GENERADA EN AAP"

LOG_FILE = "/var/log/port-monitor.log"

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.WARNING,
    format="%(asctime)s - %(levelname)s - %(message)s"
)


def check_port():

    try:
        with socket.create_connection(
            (TARGET_HOST, TARGET_PORT),
            timeout=TIMEOUT
        ):
            logging.info(
                f"Puerto {TARGET_PORT} activo en {TARGET_HOST}"
            )
            return True

    except (socket.timeout, ConnectionRefusedError, OSError) as e:

        logging.error(
            f"Puerto {TARGET_PORT} NO disponible: {e}"
        )
        return False



def trigger_aap():
    try:
        req = urllib.request.Request(
            AAP_URL,
            headers={
                "Authorization": f"Bearer {AAP_TOKEN}",
                "Content-Type": "application/json",
                "Accept": "application/json"
            },
            method="POST"
        )

        with urllib.request.urlopen(req, timeout=30) as response:
            logging.info(
                f"Workflow lanzado. HTTP {response.status}"
            )
            logging.info(response.read().decode("utf-8"))
            return response.status in (200, 201, 202)

    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")
        logging.error(f"Error HTTP AAP: {e.code}")
        logging.error(f"Detalle: {error_body}")
        return False

    except Exception as e:
        logging.error(f"Error ejecutando AAP: {e}")
        return False



def stop_monitoring():

    try:

        subprocess.run(
            ["/usr/bin/systemctl", "stop",
             "port-monitor.timer"],
            check=True
        )

        subprocess.run(
            ["/usr/bin/systemctl", "disable",
             "port-monitor.timer"],
            check=True
        )

        logging.warning(
            "Monitoreo detenido y timer deshabilitado"
        )

    except subprocess.CalledProcessError as e:

        logging.error(
            f"No fue posible detener el timer: {e}"
        )
        raise

def verify_failure():
    """
    Confirma la caída únicamente si el puerto falla en 3 verificaciones
    consecutivas. Si alguna verificación tiene éxito, descarta la caída.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        logging.warning(
            f"Verificación {attempt}/{MAX_ATTEMPTS} del puerto "
            f"{TARGET_PORT} en {TARGET_HOST}"
        )

        if check_port():
            logging.warning(
                "El puerto respondió correctamente; se descarta la caída."
            )
            return False

        if attempt < MAX_ATTEMPTS:
            logging.warning(
                f"Verificación fallida. Nuevo intento en {RETRY_INTERVAL} segundos."
            )
            time.sleep(RETRY_INTERVAL)

    logging.error(
        f"Caída confirmada: el puerto {TARGET_PORT} falló "
        f"{MAX_ATTEMPTS} verificaciones consecutivas."
    )
    return True


if __name__ == "__main__":

    if verify_failure():

        logging.warning("Iniciando procedimiento de contingencia")

        if trigger_aap():

            logging.warning("Solicitud de lanzamiento aceptada por AAP")
            stop_monitoring()

        else:

            logging.error(
                "AAP no acepto la solicitud. "
                "El monitoreo continuara."
            )
