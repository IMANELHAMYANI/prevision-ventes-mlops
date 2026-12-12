# Service d'inference : prevision des ventes et quantite de commande conseillee.
# Ordre des instructions pense pour le cache : ce qui change rarement d'abord, le code en dernier.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# bibliotheque systeme requise par LightGBM (calcul parallele)
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 1. dependances : couche reutilisee tant que requirements-api.txt ne change pas
COPY requirements-api.txt .
RUN pip install -r requirements-api.txt

# 2. code du modele (necessaire pour recharger ModeleVentes et RatioRegressor)
COPY src/__init__.py src/utils.py src/couts.py src/modeles.py src/

# 3. code de l'API et artefacts du modele champion (python -m src.exporter)
COPY api/ api/

# conteneur sans privileges : un utilisateur dedie, jamais root
RUN useradd --create-home --uid 10001 service && chown -R service:service /app
USER service

EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=4)"

# la cle d'API n'est PAS dans l'image : elle arrive par l'environnement (docker run --env-file .env)
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "2"]
