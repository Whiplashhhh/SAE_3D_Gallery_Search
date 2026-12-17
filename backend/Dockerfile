# Le code est rangé comme dans le dépôt (/app/backend/src) : config.RACINE vaut alors /app,
# et les chemins relatifs du .env (./donnees/...) tombent dans le volume monté sur /app/donnees.

# --- API (Lot C) ---------------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS api

ENV UV_LINK_MODE=copy \
    PATH=/app/backend/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp

WORKDIR /app/backend

RUN apt-get -o Acquire::Check-Valid-Until=false -o Acquire::Check-Date=false update \
    && apt-get install -y --no-install-recommends blender \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./
COPY src ./src
RUN uv sync --locked --no-dev

COPY main.py ./
COPY scripts ./scripts
# Fiches de démonstration du Lot C : pas chargées au démarrage, pour ne pas se mêler aux vrais
# modèles (voir docs/technique/deploiement.md pour les charger à la main)
COPY seed ./seed

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

# --- Téléchargement de Blender (version officielle, celle de Debian est trop ancienne) -----
FROM debian:bookworm-slim AS blender

ARG BLENDER_VERSION=5.2.5

RUN apt-get -o Acquire::Check-Valid-Until=false -o Acquire::Check-Date=false update \
    && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL "https://download.blender.org/release/Blender${BLENDER_VERSION%.*}/blender-${BLENDER_VERSION}-linux-x64.tar.xz" \
    | tar -xJ -C /opt \
    && mv "/opt/blender-${BLENDER_VERSION}-linux-x64" /opt/blender

# --- Indexeur (Lots A puis B) : surveille donnees/modeles, rend puis écrit les fiches ------
FROM api AS indexeur

# Bibliothèques système chargées par Blender, même sans interface
RUN apt-get -o Acquire::Check-Valid-Until=false -o Acquire::Check-Date=false update \
    && apt-get install -y --no-install-recommends \
        libegl1 libgl1 libice6 libsm6 libx11-6 libxfixes3 libxi6 libxkbcommon0 \
        libxrender1 libxxf86vm1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=blender /opt/blender /opt/blender
# BLENDER_BIN=blender (valeur du .env) reste valable
RUN ln -s /opt/blender/blender /usr/local/bin/blender && blender --version

# Pas de carte graphique dans le conteneur : EEVEE est impossible, on rend avec Cycles sur CPU
ENV MOTEUR_RENDU=CYCLES

WORKDIR /app

CMD ["python", "backend/scripts/surveiller_modeles.py"]
