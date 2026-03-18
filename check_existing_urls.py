"""Check if any companies in DB have leadership_url populated"""
import os
import sys
import snowflake.connector
from dotenv import load_dotenv

# Fix encoding for Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

load_dotenv()

conn = snowflake.connector.connect(
    account=os.getenv('SNOWFLAKE_ACCOUNT'),
    user=os.getenv('SNOWFLAKE_USER'),
    password=os.getenv('SNOWFLAKE_PASSWORD'),
    warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
    database=os.getenv('SNOWFLAKE_DATABASE'),
    schema=os.getenv('SNOWFLAKE_SCHEMA')
)
cur = conn.cursor()

try:
    print("=" * 70)
    print("CHECKING EXISTING COMPANIES FOR LEADERSHIP_URL")
    print("=" * 70)

    # Count total companies
    cur.execute("SELECT COUNT(*) FROM COMPANIES WHERE is_deleted = FALSE")
    total = cur.fetchone()[0]
    print(f"\nTotal companies: {total}")

    # Count companies with leadership_url
    cur.execute("""
        SELECT COUNT(*) FROM COMPANIES
        WHERE is_deleted = FALSE
        AND leadership_url IS NOT NULL
        AND leadership_url != ''
    """)
    with_url = cur.fetchone()[0]
    print(f"Companies with leadership_url: {with_url}")

    # Count companies with NULL or empty
    cur.execute("""
        SELECT COUNT(*) FROM COMPANIES
        WHERE is_deleted = FALSE
        AND (leadership_url IS NULL OR leadership_url = '')
    """)
    without_url = cur.fetchone()[0]
    print(f"Companies without leadership_url: {without_url}")

    # Show some examples
    print("\n" + "=" * 70)
    print("SAMPLE COMPANIES:")
    print("=" * 70)
    cur.execute("""
        SELECT name, ticker,
               CASE
                   WHEN leadership_url IS NULL THEN '<NULL>'
                   WHEN leadership_url = '' THEN '<EMPTY STRING>'
                   ELSE leadership_url
               END as url_status
        FROM COMPANIES
        WHERE is_deleted = FALSE
        ORDER BY created_at DESC
        LIMIT 10
    """)

    rows = cur.fetchall()
    for row in rows:
        print(f"  {row[1]:10s} | {row[0]:30s} | {row[2]}")

    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    if with_url == 0:
        print("⚠️  NO companies have leadership_url populated!")
        print("   This confirms the issue - URLs are not being stored.")
    else:
        print(f"✓ {with_url} companies have URLs stored correctly")

except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()
finally:
    cur.close()
    conn.close()
