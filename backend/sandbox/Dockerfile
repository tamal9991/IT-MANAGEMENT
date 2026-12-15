# The one sandbox image for every OS: generated tools, their pytest tests and the shell agent all run here.
FROM python:3.12-slim
RUN pip install --no-cache-dir "pytest==9.*"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 HOME=/tmp
WORKDIR /work
