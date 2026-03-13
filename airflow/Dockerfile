FROM apache/airflow:2.8.1-python3.11

USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

USER airflow

# Step 1 — core deps matching local project
RUN pip install --no-cache-dir \
    "numpy>=1.26.0,<2.0.0"

# Step 2 — torch CPU only (avoids 2GB CUDA download)
RUN pip install --no-cache-dir \
    torch \
    --index-url https://download.pytorch.org/whl/cpu

# Step 3 — sentence-transformers matching local project (>=5.2.3)
RUN pip install --no-cache-dir \
    "sentence-transformers>=5.2.3,<6.0.0"

# Step 4 — chromadb + BM25 matching local project
RUN pip install --no-cache-dir \
    "chromadb>=1.5.2,<2.0.0" \
    "rank-bm25>=0.2.2,<0.3.0"

# Step 5 — existing project dependencies matching local project
RUN pip install --no-cache-dir \
    "structlog>=25.5.0,<26.0.0" \
    "pydantic>=2.6,<3.0" \
    "boto3>=1.34.0,<2.0.0" \
    "snowflake-connector-python>=4.2.0,<5.0.0" \
    "sec-edgar-downloader>=5.0.3,<6.0.0" \
    "pdfplumber>=0.11.9,<0.12.0" \
    "PyPDF2" \
    "apache-airflow-providers-snowflake" \
    "apache-airflow-providers-amazon"