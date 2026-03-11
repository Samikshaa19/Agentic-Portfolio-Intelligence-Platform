FROM apache/airflow:2.8.1-python3.11

USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

USER airflow

# Step 1 — core deps that everything else depends on, pinned to known-good versions
RUN pip install --no-cache-dir \
    "typing_extensions==4.9.0" \
    "numpy==1.26.4"

# Step 2 — torch CPU only (avoids 2GB CUDA download)
RUN pip install --no-cache-dir \
    "torch==2.0.1" \
    --index-url https://download.pytorch.org/whl/cpu

# Step 3 — transformers pinned to work with torch 2.0.1
RUN pip install --no-cache-dir \
    "transformers==4.35.2" \
    "tokenizers==0.15.0" \
    "huggingface-hub==0.19.4"

# Step 4 — sentence-transformers pinned to work with transformers 4.35
RUN pip install --no-cache-dir \
    "sentence-transformers==2.2.2"

# Step 5 — chromadb + BM25
RUN pip install --no-cache-dir \
    "chromadb==0.4.24" \
    "rank-bm25==0.2.2"

# Step 6 — existing project dependencies
RUN pip install --no-cache-dir \
    "structlog==25.1.0" \
    "pydantic>=2.0" \
    "boto3" \
    "snowflake-connector-python" \
    "sec-edgar-downloader" \
    "pdfplumber" \
    "PyPDF2" \
    "apache-airflow-providers-snowflake" \
    "apache-airflow-providers-amazon"