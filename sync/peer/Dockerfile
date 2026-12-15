# The backend of this repository plus the Azure storage plug-in, for the second side of the sync.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=backend requirements.txt requirements-mcp.txt requirements-backup.txt ./
COPY requirements.txt requirements-peer.txt
RUN pip install --no-cache-dir -r requirements.txt -r requirements-mcp.txt -r requirements-backup.txt -r requirements-peer.txt
COPY --from=backend . .
COPY exams_azure exams_azure
