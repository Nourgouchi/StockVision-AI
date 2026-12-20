FROM python:3.12-slim-bookworm

WORKDIR /workspace
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY stockvision stockvision
COPY streamlit_app.py .
COPY .streamlit .streamlit
COPY scripts/register_cdc.py scripts/register_cdc.py
CMD ["python", "-m", "uvicorn", "stockvision.api:app", "--host", "0.0.0.0", "--port", "8000"]
