# Image Docker de l'application DataVision BI (Flask).
#
# Construire à la main :   docker build -t datavision-web ./06-web
# En pratique, c'est docker-compose.yml (à la racine du dépôt) qui s'en charge.

FROM python:3.11-slim

# Pas de fichiers .pyc ; messages affichés tout de suite dans « docker compose logs ».
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 1) Les dépendances d'abord. Docker garde cette étape en mémoire tant que
#    requirements.txt ne change pas : modifier le code ne réinstalle pas tout.
#    gunicorn est le serveur de production (python app.py est réservé au développement).
COPY requirements.txt .
RUN pip install -r requirements.txt gunicorn==26.2.0

# 2) Ensuite le code (tout ce que .dockerignore n'exclut pas).
COPY . .

# 3) Le site tourne sans droits d'administrateur.
#    /app/runtime : dossier où le site écrit son fichier d'inscriptions (monté en volume).
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /app/runtime \
    && chown -R appuser:appuser /app/runtime /app/data
USER appuser

EXPOSE 5000

# Toutes les 30 s, Docker demande la page de connexion pour savoir si le site répond.
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/', timeout=4)"

# 1 processus + 4 threads : le site charge ses modèles en mémoire au démarrage (~2 s, ~170 Mo).
CMD ["gunicorn", "app:app", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--timeout", "120", "--access-logfile", "-"]