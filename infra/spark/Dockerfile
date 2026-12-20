FROM python:3.11-slim-bookworm AS spark

RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources && apt-get -o Acquire::Retries=3 update \
    && apt-get -o Acquire::Retries=3 install -y --no-install-recommends openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY requirements.txt requirements-data.txt ./
RUN pip install --timeout 90 --retries 4 --no-cache-dir -r requirements-data.txt
COPY stockvision stockvision
COPY scripts/check_delta.py scripts/check_delta.py
RUN mkdir -p /artifacts/models /lakehouse

FROM spark AS airflow
RUN python -m venv /opt/airflow-venv \
    && /opt/airflow-venv/bin/pip install --timeout 90 --retries 4 --no-cache-dir "apache-airflow==2.10.5" \
       --constraint https://raw.githubusercontent.com/apache/airflow/constraints-2.10.5/constraints-3.11.txt
COPY orchestration orchestration
