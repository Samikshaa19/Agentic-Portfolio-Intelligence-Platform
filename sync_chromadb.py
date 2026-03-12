"""
Sync ChromaDB data from S3 (or other cloud storage).
Run this after git pull to restore your vector database.

Usage:
    python sync_chromadb.py download  # Download from S3
    python sync_chromadb.py upload    # Upload to S3
"""

import os
import sys
import boto3
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Configuration
S3_BUCKET = os.getenv("S3_BUCKET", "pe-orgair-documents")
S3_PREFIX = "chromadb_data/"
LOCAL_DIR = "./chroma_data"

# Support both AWS_REGION and AWS_DEFAULT_REGION
if not os.getenv("AWS_DEFAULT_REGION") and os.getenv("AWS_REGION"):
    os.environ["AWS_DEFAULT_REGION"] = os.getenv("AWS_REGION")

# Verify AWS credentials are set
if not os.getenv("AWS_ACCESS_KEY_ID") or not os.getenv("AWS_SECRET_ACCESS_KEY"):
    print("ERROR: AWS credentials not found!")
    print("\nAdd to your .env file:")
    print("  AWS_ACCESS_KEY_ID=your-key")
    print("  AWS_SECRET_ACCESS_KEY=your-secret")
    print("  AWS_DEFAULT_REGION=us-east-1")
    sys.exit(1)

def download_from_s3():
    """Download ChromaDB data from S3 to local directory."""
    print(f"Downloading ChromaDB from s3://{S3_BUCKET}/{S3_PREFIX}...")
    
    s3 = boto3.client('s3')
    
    # List all objects in the S3 prefix
    paginator = s3.get_paginator('list_objects_v2')
    pages = paginator.paginate(Bucket=S3_BUCKET, Prefix=S3_PREFIX)
    
    file_count = 0
    for page in pages:
        if 'Contents' not in page:
            print("No ChromaDB data found in S3")
            return
        
        for obj in page['Contents']:
            s3_key = obj['Key']
            
            # Skip directory markers
            if s3_key.endswith('/'):
                continue
            
            # Construct local file path
            relative_path = s3_key[len(S3_PREFIX):]
            local_path = os.path.join(LOCAL_DIR, relative_path)
            
            # Create directories if needed
            os.makedirs(os.path.dirname(local_path), exist_ok=True)
            
            # Download file
            print(f"   Downloading {relative_path}...")
            s3.download_file(S3_BUCKET, s3_key, local_path)
            file_count += 1
    
    print(f"Downloaded {file_count} files")

def clean_s3_prefix():
    """Delete all existing files in S3 prefix before upload."""
    print(f"🧹 Cleaning old ChromaDB data from S3...")
    
    s3 = boto3.client('s3')
    
    # List all objects
    paginator = s3.get_paginator('list_objects_v2')
    pages = paginator.paginate(Bucket=S3_BUCKET, Prefix=S3_PREFIX)
    
    objects_to_delete = []
    for page in pages:
        if 'Contents' in page:
            for obj in page['Contents']:
                objects_to_delete.append({'Key': obj['Key']})
    
    # Delete in batches of 1000 (S3 limit)
    if objects_to_delete:
        for i in range(0, len(objects_to_delete), 1000):
            batch = objects_to_delete[i:i+1000]
            s3.delete_objects(
                Bucket=S3_BUCKET,
                Delete={'Objects': batch}
            )
        print(f"   Deleted {len(objects_to_delete)} old files")
    else:
        print("   No old files to delete")

def upload_to_s3(clean=True):
    """
    Upload local ChromaDB data to S3.
    
    Args:
        clean: If True, delete all existing S3 files before upload (recommended)
    """
    print(f"Uploading ChromaDB to s3://{S3_BUCKET}/{S3_PREFIX}...")
    
    if not os.path.exists(LOCAL_DIR):
        print(f"Error: {LOCAL_DIR} does not exist")
        return
    
    s3 = boto3.client('s3')
    
    # Clean S3 first (remove orphaned files)
    if clean:
        clean_s3_prefix()
    
    file_count = 0
    for root, dirs, files in os.walk(LOCAL_DIR):
        for file in files:
            local_path = os.path.join(root, file)
            relative_path = os.path.relpath(local_path, LOCAL_DIR)
            s3_key = S3_PREFIX + relative_path.replace('\\', '/')
            
            print(f"   Uploading {relative_path}...")
            s3.upload_file(local_path, S3_BUCKET, s3_key)
            file_count += 1
    
    print(f"Uploaded {file_count} files")

def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ['download', 'upload']:
        print("Usage: python sync_chromadb.py [download|upload]")
        sys.exit(1)
    
    action = sys.argv[1]
    
    if action == 'download':
        download_from_s3()
    else:
        upload_to_s3()

if __name__ == "__main__":
    main()