# Image de l'application de démonstration (aucune dépendance externe)
# Image de base tirée de la galerie publique ECR (évite les limites de téléchargement de Docker Hub)
FROM public.ecr.aws/docker/library/python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8080

WORKDIR /app
COPY app.py .

# Utilisateur non-root (UID numérique, requis par runAsNonRoot côté Kubernetes)
USER 10001
EXPOSE 8080
CMD ["python", "/app/app.py"]
