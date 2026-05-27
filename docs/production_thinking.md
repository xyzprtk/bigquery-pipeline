# Production Considerations

This document outlines how this pipeline would be deployed, monitored, and scaled in a production environment.

## Scheduling

### Recommended Approach: Cloud Scheduler + Cloud Run Jobs

**Why Cloud Run Jobs?**
- Serverless infrastructure with no VM maintenance
- Supports longer execution times (up to 60 minutes vs 9 minutes for Cloud Functions)
- Containerized deployment for reproducibility
- Built-in retry policies configurable via Cloud Scheduler
- Native integration with Cloud Monitoring for logging and alerting

**Implementation:**
```bash
# Containerize the pipeline
cat > Dockerfile <<EOF
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "main.py"]
EOF

# Build and push to Google Container Registry
gcloud builds submit --tag gcr.io/tacheon-assessment-task2/crypto-pipeline

# Create Cloud Run Job
gcloud run jobs create crypto-pipeline-job \
  --image gcr.io/tacheon-assessment-task2/crypto-pipeline \
  --region us-central1 \
  --max-retries 3 \
  --task-timeout 10m \
  --set-env-vars="BQ_PROJECT_ID=tacheon-assessment-task2,BQ_DATASET_ID=crypto_market,BQ_TABLE_ID=coin_snapshots"

# Schedule daily execution at 9 AM UTC
gcloud scheduler jobs create http crypto-pipeline-schedule \
  --schedule="0 9 * * *" \
  --uri="https://us-central1-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/tacheon-assessment-task2/jobs/crypto-pipeline-job:run" \
  --http-method=POST \
  --oauth-service-account-email=crypto-pipeline-sa@tacheon-assessment-task2.iam.gserviceaccount.com
```

**Alternative Approaches:**
- **Airflow/Cloud Composer:** For complex DAGs with dependencies
- **Kubernetes CronJob:** For teams already using Kubernetes
- **GitHub Actions:** For simpler CI/CD integration

## Observability

### Logging Strategy

The pipeline uses structured JSON logging with consistent event names:

```json
{
  "timestamp": "2026-05-27T10:00:00",
  "level": "INFO",
  "event": "pipeline_complete",
  "rows_loaded": 300,
  "target_date": "2026-05-27"
}
```

**Key Events to Monitor:**
- `pipeline_start` / `pipeline_complete`: Track execution duration
- `api_fetch_success` / `api_fetch_error`: Monitor API health
- `bq_load_complete` / `bq_load_error`: Track data warehouse writes
- `transform_dedup`: Identify duplicate data issues

### Alerting Setup

**Cloud Monitoring Alerts:**

1. **Pipeline Failure Alert**
   - Filter: `severity=ERROR AND resource.type="cloud_run_job"`
   - Threshold: Alert if ERROR count > 0 in 5 minutes
   - Notification: Email/Slack/PagerDuty

2. **Data Freshness Check**
   ```sql
   -- Run daily to verify data is current
   SELECT
       COUNT(*) AS row_count,
       MAX(snapshot_timestamp) AS latest_snapshot
   FROM `crypto_market.coin_snapshots`
   WHERE snapshot_date = CURRENT_DATE();
   ```
   - Alert if `row_count = 0` or `latest_snapshot` is older than expected

3. **API Rate Limit Alert**
   - Filter: `event="api_rate_limit"`
   - Threshold: Alert if rate limit hits > 3 times in 1 hour
   - Action: Consider increasing request spacing or upgrading API tier

### Metrics to Track

| Metric | Purpose | Target |
|--------|---------|--------|
| Pipeline duration | Performance monitoring | < 5 minutes |
| Rows fetched | Data volume tracking | ~300 coins per run |
| API error rate | API health | < 1% |
| BigQuery load time | Warehouse performance | < 2 minutes |
| Duplicate records | Data quality | 0 duplicates |

## Scaling to 10x Data Volume

### Current Bottlenecks

| Layer | Current Approach | Limitation |
|-------|------------------|------------|
| API Extraction | Sequential `requests` with pagination | Rate limited to ~10-30 req/min |
| Transformation | `pandas` in-memory processing | Memory-bound for large datasets |
| Storage Loading | Direct `load_table_from_dataframe()` | Network transfer bottleneck |

### Scaling Strategies

**API Extraction:**
- **Async HTTP:** Use `httpx` or `aiohttp` with `asyncio` for concurrent requests
- **Request Chunking:** Split requests by coin ID ranges instead of pagination
- **Token Bucket:** Implement client-side rate limiting to stay within API quotas
- **Caching Layer:** Cache responses in Redis for frequently accessed data

**Transformation:**
- **Polars:** Replace pandas with polars for multi-core, lazy evaluation
- **Apache Beam:** For distributed processing across multiple workers
- **Incremental Processing:** Only transform coins that changed since last run

**Storage Loading:**
- **Staging in GCS:** Write Parquet files to Cloud Storage, then use BigQuery Load Job
- **Streaming Inserts:** Use BigQuery streaming API for real-time updates (higher cost)
- **Partitioned Writes:** Write to date-partitioned files in GCS for better organization

**BigQuery Optimization:**
- **Clustering:** Already implemented on `id` and `market_cap_tier`
- **Materialized Views:** Pre-compute expensive aggregations
- **Partitioning:** Already implemented on `snapshot_date`
- **Slot Reservations:** Upgrade from sandbox to reserved slots for guaranteed capacity

**Infrastructure:**
- **Dataflow:** Use Apache Beam on Dataflow for stream/batch hybrid processing
- **Kubernetes:** Deploy on GKE with horizontal pod autoscaling
- **Cloud Functions:** For lightweight, event-driven triggers

### Example: Async API Fetching

```python
import asyncio
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

@retry(stop=stop_after_attempt(5), wait=wait_exponential(multiplier=1, min=2, max=60))
async def fetch_page_async(client: httpx.AsyncClient, page: int) -> list[dict]:
    """Async version of fetch_page for concurrent requests."""
    params = {
        "vs_currency": config.coingecko_vs_currency,
        "per_page": config.coingecko_per_page,
        "page": page,
    }
    
    response = await client.get(
        config.coingecko_api_endpoint,
        params=params,
        timeout=30.0
    )
    response.raise_for_status()
    return response.json()


async def fetch_all_pages_async() -> list[dict]:
    """Fetch all pages concurrently with rate limiting."""
    async with httpx.AsyncClient() as client:
        # Create tasks for all pages
        tasks = [
            fetch_page_async(client, page)
            for page in range(1, config.coingecko_max_pages + 1)
        ]
        
        # Execute concurrently (respecting rate limits via tenacity)
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Flatten results
        all_data = []
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"Failed to fetch page: {result}")
                continue
            all_data.extend(result)
        
        return all_data
```

## Data Quality Assurance

### Validation Checks

1. **Schema Validation:** Use pydantic models to validate API responses
2. **Null Checks:** Ensure critical fields (id, symbol, price) are not null
3. **Range Checks:** Validate numeric fields are within expected ranges
4. **Freshness:** Verify data timestamps are recent

### Data Quality Frameworks

For production, consider integrating:
- **Great Expectations:** Comprehensive data validation and profiling
- **Soda Core:** SQL-based data quality checks
- **dbt Tests:** Built-in testing for data transformations

### Example Data Quality Query

```sql
-- Daily data quality report
SELECT
    snapshot_date,
    COUNT(*) AS total_coins,
    COUNTIF(current_price IS NULL) AS missing_prices,
    COUNTIF(market_cap IS NULL) AS missing_market_cap,
    AVG(price_change_percentage_24h) AS avg_change,
    STDDEV(current_price) AS price_stddev
FROM `crypto_market.coin_snapshots`
WHERE snapshot_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY)
GROUP BY snapshot_date
ORDER BY snapshot_date DESC;
```

## Cost Optimization

### BigQuery Sandbox Limitations

- **Query Processing:** 1 TB per month (free)
- **Storage:** 10 GB for first 3 months, then pay-as-you-go
- **No SLA:** Not suitable for production workloads

### Cost Reduction Strategies

1. **Partitioning:** Already implemented to reduce query costs
2. **Clustering:** Already implemented to optimize common queries
3. **Query Optimization:** Use `SELECT` specific columns instead of `SELECT *`
4. **Materialized Views:** Cache expensive aggregations
5. **Scheduled Queries:** Use BigQuery scheduled queries for recurring reports

### Estimated Costs (Production)

| Resource | Usage | Estimated Cost |
|----------|-------|----------------|
| BigQuery Storage | ~100 MB/day = ~3 GB/month | $0.06/month |
| BigQuery Queries | ~10 GB queried/day | $0.50/day |
| Cloud Run Jobs | 5 min execution, 1 GB RAM | $0.0005/run |
| Cloud Scheduler | 1 job/day | Free (first 3 jobs) |
| **Total** | | **~$15/month** |

## Security Considerations

1. **Service Account Permissions:** Use least-privilege IAM roles
   - BigQuery Data Editor (read/write data)
   - BigQuery Job User (run queries)

2. **Secret Management:**
   - Store API keys in Secret Manager, not environment variables
   - Rotate credentials regularly

3. **Network Security:**
   - Use VPC Service Controls to restrict data access
   - Enable audit logging for all BigQuery operations

4. **Data Encryption:**
   - BigQuery encrypts data at rest by default
   - Use customer-managed encryption keys (CMEK) for sensitive data

## Disaster Recovery

### Backup Strategy

1. **Cross-Region Replication:** Copy BigQuery dataset to secondary region
2. **Point-in-Time Recovery:** Enable BigQuery time travel (7-day history)
3. **Export to GCS:** Periodically export data to Cloud Storage for archival

### Recovery Procedures

1. **Pipeline Failure:** Automatic retries via Cloud Scheduler
2. **Data Corruption:** Restore from BigQuery time travel or GCS backup
3. **Region Outage:** Failover to secondary region replica

## Future Enhancements

1. **Incremental Loading:** Only fetch coins that changed since last run
2. **Historical Backfill:** Load past data for trend analysis
3. **Real-Time Streaming:** Use WebSocket API for live price updates
4. **Dashboard:** Build Looker Studio or Metabase dashboard for visualization
5. **CI/CD Pipeline:** Automate testing and deployment with GitHub Actions
6. **Data Lineage:** Track data flow from API to warehouse
7. **Alerting Integration:** Send Slack notifications on pipeline success/failure
