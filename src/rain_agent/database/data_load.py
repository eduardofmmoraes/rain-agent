import math
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import openmeteo_requests
import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
BANCO = Path(__file__).resolve().parent / "db.sqlite3"


def obter_coordenadas(local: str) -> tuple[str, float, float, str]:
    local_limpo = local.strip()

    params = {
        "name": local_limpo,
        "count": 1,
        "language": "pt",
        "format": "json",
    }
    resp = requests.get(GEOCODING_URL, params=params, timeout=10)
    resp.raise_for_status()

    if not resp.text.strip():
        return f"Resposta vazia da API de geocodificação (status {resp.status_code}) para '{local_limpo}'."

    dados = resp.json()
    resultados = dados.get("results")
    if not resultados:
        raise ValueError(f"Local '{local}' não encontrado na API de geocodificação.")

    primeiro = resultados[0]
    nome_oficial = primeiro["name"].lower()
    latitude = primeiro["latitude"]
    longitude = primeiro["longitude"]
    timezone = primeiro.get("timezone", "auto")
    return nome_oficial, latitude, longitude, timezone


def baixar_chuva(
    local: str,
    start_date: str = "2025-01-01",
    end_date: str = "2025-12-31",
) -> list[tuple[str, str, float | None]]:
    nome_oficial, latitude, longitude, timezone = obter_coordenadas(local)

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date,
        "end_date": end_date,
        "daily": "precipitation_sum",
        "timezone": timezone,
    }
    om = openmeteo_requests.Client()
    resposta = om.weather_api(ARCHIVE_URL, params=params)[0]

    diario = resposta.Daily()
    chuva = diario.Variables(0)

    inicio = diario.Time() + resposta.UtcOffsetSeconds()
    intervalo = diario.Interval()

    linhas = []
    for i in range(chuva.ValuesLength()):
        dia = datetime.fromtimestamp(inicio + i * intervalo, tz=UTC).date()
        valor = float(chuva.Values(i))
        linhas.append(
            (nome_oficial, dia.isoformat(), None if math.isnan(valor) else valor)
        )
    return linhas


def salvar(linhas: list[tuple[str, str, float | None]]) -> None:
    with sqlite3.connect(BANCO) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS chuva ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " local TEXT,"
            " data TEXT,"
            " precipitacao_mm REAL,"
            " UNIQUE(local, data)"
            ")"
        )

        conn.executemany(
            "INSERT OR REPLACE INTO chuva (local, data, precipitacao_mm) VALUES (?, ?, ?)",
            linhas,
        )