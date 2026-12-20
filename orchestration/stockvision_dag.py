"""Run the academic batch, model training and decision export in order."""
from datetime import timedelta
import os
import subprocess
import sys
from pathlib import Path

from airflow.decorators import dag, task
from pendulum import datetime

ROOT = Path(os.getenv("STOCKVISION_HOME", "/workspace"))


def run(*args):
    subprocess.run([os.getenv("STOCKVISION_PYTHON", sys.executable), "-m", *args], cwd=ROOT, check=True)


@dag(dag_id="stockvision_batch", start_date=datetime(2025, 1, 1, tz="UTC"),
     schedule=os.getenv("STOCKVISION_SCHEDULE") or None, catchup=False,
     max_active_runs=1, dagrun_timeout=timedelta(hours=3),
     default_args={"owner": "stockvision", "retries": 2,
                   "retry_delay": timedelta(minutes=2), "retry_exponential_backoff": True,
                   "execution_timeout": timedelta(minutes=45)},
     tags=["stockvision", "quality", "lakehouse"])
def stockvision_batch():
    @task
    def preflight():
        run("stockvision.controls", "preflight")

    @task
    def reconcile_gold():
        run("stockvision.controls", "reconcile")

    @task
    def validate_predictions():
        run("stockvision.controls", "models")

    @task
    def review_retention():
        run("stockvision.governance")

    @task
    def ingest_and_validate():
        folder = os.getenv("FAVORITA_DIRECTORY")
        if folder:
            run("stockvision.spark_jobs", "batch", "--directory", folder)
        elif os.getenv("STOCKVISION_SOURCE") == "pieces":
            run("stockvision.spark_jobs", "batch", "--pieces")
        elif os.getenv("STOCKVISION_SOURCE") == "olist":
            run("stockvision.spark_jobs", "batch", "--olist", "/input/olist.zip")
        elif os.getenv("STOCKVISION_SOURCE") == "auto":
            run("stockvision.spark_jobs", "batch", "--auto")
        else:
            run("stockvision.spark_jobs", "batch")

    @task
    def train_models():
        run("stockvision.ml")

    @task
    def export_decisions():
        run("stockvision.pipeline", "export-decisions")

    checked = reconcile_gold()
    preflight() >> ingest_and_validate() >> checked
    checked >> train_models() >> validate_predictions() >> export_decisions()
    checked >> review_retention()


stockvision_batch()
