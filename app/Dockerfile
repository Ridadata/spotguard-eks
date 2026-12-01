# Demo application image (no third-party dependencies).
# Base image pulled from the Amazon ECR Public Gallery (avoids Docker Hub pull rate limits).
FROM public.ecr.aws/docker/library/python:3.13-slim

LABEL org.opencontainers.image.title="spot-demo" \
      org.opencontainers.image.description="Demo app for Kubernetes on Amazon EC2 Spot (ENSAH)" \
      org.opencontainers.image.source="https://github.com/Ridadata/spot-k8s-ensah"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8080

WORKDIR /app
COPY app.py .

# Non-root user (numeric UID, required by runAsNonRoot in Kubernetes)
USER 10001
EXPOSE 8080
CMD ["python", "/app/app.py"]
