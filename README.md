# Bigquery-Pipeline

End-to-end data pipeline for cryptocurrency market data extraction, transformation, and loading into BigQuery.

## Project Structure

```
Bigquery-Pipeline/
├── config.py       # Configuration management with pydantic-settings
├── fetch.py        # API extraction with retry logic
├── transform.py    # Data transformation and derived fields
├── load.py         # BigQuery loading with partitioning
├── main.py         # Pipeline orchestrator
├── .env.example    # Environment variable template
├── requirements.txt
├── sql/            # BigQuery SQL queries
│   ├── create_table.sql
│   ├── summary_volatility.sql
│   ├── summary_market_tiers.sql
│   └── summary_trends.sql
├── tests/          # Unit and integration tests
│   ├── __init__.py
│   ├── test_fetch.py
│   ├── test_transform.py
│   └── test_load.py
└── docs/           # Documentation
    └── production_thinking.md
```

## Overview

This pipeline extracts cryptocurrency market data from the CoinGecko API, transforms it by adding analytical derived fields, and loads it into BigQuery with time-based partitioning for efficient querying.

### Why CoinGecko?

**Rich Nested JSON Structure**
The API returns complex nested data requiring flattening (e.g., `roi.times`, `roi.currency`), demonstrating data transformation capabilities.

**Natural Derived Fields**
Crypto data enables meaningful analytical calculations:
- Volatility flags based on price movements
- Market cap tier categorization
- Price-to-ATH ratios
- Supply circulation percentages

**Real-World Relevance**
Cryptocurrency data is volatile and time-sensitive, requiring robust error handling and retry logic.

**Rate Limits**
The free tier enforces rate limits (10–30 calls/minute), forcing implementation of exponential backoff and retry strategies.

**No API Key Required**
Simplifies setup while still demonstrating production-ready patterns.

## Setup Instructions

### Prerequisites

- Python 3.11 or higher
- Google Cloud SDK (`gcloud`)
- Git

### 1. GCP Project Setup

**Create a GCP Project:**
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Click project selector > "NEW PROJECT"
3. Enter project name (e.g., `bigquery-crypto-pipeline`)
4. Click "CREATE"

**Enable BigQuery API:**
1. Navigate to APIs & Services > Library
2. Search for "BigQuery API"
3. Click "ENABLE"

**Create Service Account:**
1. Navigate to IAM & Admin > Service Accounts
2. Click "CREATE SERVICE ACCOUNT"
3. Name: `bigquery-pipeline-sa`
4. Grant roles:
   - BigQuery Data Editor
   - BigQuery Job User
5. Create and download JSON key

**Secure the Key:**
```bash
mkdir -p ~/.config/gcloud
mv ~/Downloads/bigquery-crypto-*.json ~/.config/gcloud/bigquery-sa-key.json
chmod 600 ~/.config/gcloud/bigquery-sa-key.json
```

**Create BigQuery Dataset:**
```bash
bq mk --location=US crypto_market
```

### 2. Python Environment Setup

```bash
cd Bigquery-Pipeline
python3.11 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure Environment

```bash
cp .env.example .env
# Edit .env with your BigQuery project ID
```

**Set Google Cloud Credentials:**
```bash
export GOOGLE_APPLICATION_CREDENTIALS="$HOME/.config/gcloud/bigquery-sa-key.json"
```

## Running the Pipeline

### Execute the Full Pipeline

```bash
python main.py
```

The pipeline will:
1. Extract data from CoinGecko API (up to 300 coins across 3 pages)
2. Transform data by flattening JSON and adding derived fields
3. Load data into BigQuery with date-based partitioning

### Run Tests

```bash
pytest tests/ -v
```

**With Coverage:**
```bash
pytest tests/ --cov=. --cov-report=html
```

### Query BigQuery

```bash
bq query --use_legacy_sql=false \
  "SELECT symbol, current_price, volatility_flag 
   FROM \`crypto_market.coin_snapshots\` 
   WHERE snapshot_date = CURRENT_DATE() 
   LIMIT 10"
```

## Architecture

### Data Flow

```
CoinGecko API (v3)
    ↓
Fetch Module (fetch.py)
  - requests + tenacity (exponential backoff)
  - Handle 429, 5xx, 4xx errors
  - Structured JSON logging
    ↓
Transform Module (transform.py)
  - Flatten nested JSON (pandas.json_normalize)
  - Type casting and null handling
  - Derived fields:
    - volatility_flag (abs(price_change_24h) > 5%)
    - market_cap_tier (Large/Mid/Small/Micro)
    - price_to_ath_ratio (current_price / ath)
    - supply_circulation_pct (circulating / total)
    - volume_to_mcap_ratio (volume / market_cap)
    ↓
Load Module (load.py)
  - google-cloud-bigquery client
  - Explicit schema (TIMESTAMP, FLOAT64, STRING, BOOLEAN)
  - Time partitioning by date (DAY)
  - Idempotent loading (WRITE_TRUNCATE on partition)
    ↓
BigQuery Data Warehouse
  - Dataset: crypto_market
  - Table: coin_snapshots (partitioned by snapshot_date)
  - Clustered by id, market_cap_tier
```

### Error Handling Strategy

**API Errors:**
- **429 (Rate Limit):** Retry with exponential backoff, respect `Retry-After` header
- **4xx (Client Error):** Fail fast, do not retry
- **5xx (Server Error):** Retry with exponential backoff
- **Timeout:** Retry like server errors

**Data Quality:**
- **Null Fields:** Keep as NULL in BigQuery, do not invent defaults
- **Duplicates:** Deduplicate on (id, snapshot_date) before loading
- **Type Mismatches:** Use `pd.to_numeric(..., errors='coerce')` to convert invalid values to NaN

**Idempotency:**
- Use `WRITE_TRUNCATE` on specific partition (table$YYYYMMDD)
- Re-running for the same date overwrites, not appends

## Derived Fields

| Field | Formula | Purpose |
|-------|---------|---------|
| `volatility_flag` | `abs(price_change_percentage_24h) > 0.05` | Flag coins with >5% daily movement |
| `market_cap_tier` | Large (≥$100B), Mid (≥$10B), Small (≥$1B), Micro (<$1B) | Bucket coins by size |
| `price_to_ath_ratio` | `current_price / ath` | Show distance from all-time high |
| `supply_circulation_pct` | `(circulating_supply / total_supply) * 100` | Percentage of supply in circulation |
| `volume_to_mcap_ratio` | `total_volume / market_cap` | Liquidity indicator |
| `price_range_24h_pct` | `((high_24h - low_24h) / low_24h) * 100` | Daily price volatility range |

## SQL Queries

### Table Creation

See `sql/create_table.sql` for the partitioned and clustered table DDL.

### Analytical Queries

**Volatility Analysis** (`sql/summary_volatility.sql`):
Top 20 most volatile coins in the last 7 days with volatility ratios.

**Market Cap Distribution** (`sql/summary_market_tiers.sql`):
Distribution of coins by market cap tier with average daily changes.

**Price Trends** (`sql/summary_trends.sql`):
Daily price trends for top 10 coins with 7-day moving averages.

## Production Considerations

See `docs/production_thinking.md` for detailed discussion on:

- **Scheduling:** Cloud Scheduler + Cloud Run Jobs setup
- **Observability:** Structured logging, alerting, and metrics
- **Scaling:** Strategies for 10x data volume
- **Cost Optimization:** BigQuery sandbox vs production costs
- **Security:** IAM roles, secret management, network security
- **Disaster Recovery:** Backup strategies and recovery procedures

## Configuration

All configuration is managed via environment variables or `.env` file:

| Variable | Default | Description |
|----------|---------|-------------|
| `BQ_PROJECT_ID` | `bigquery-crypto-pipeline` | GCP project ID |
| `BQ_DATASET_ID` | `crypto_market` | BigQuery dataset |
| `BQ_TABLE_ID` | `coin_snapshots` | BigQuery table |
| `COINGECKO_API_ENDPOINT` | `https://api.coingecko.com/api/v3/coins/markets` | API endpoint |
| `COINGECKO_VS_CURRENCY` | `usd` | Currency for prices |
| `COINGECKO_PER_PAGE` | `100` | Coins per page (max 250) |
| `COINGECKO_MAX_PAGES` | `3` | Maximum pages to fetch |
| `VOLATILITY_THRESHOLD` | `0.05` | Threshold for volatility flag |
| `LOG_LEVEL` | `INFO` | Logging level |

## Dependencies

All dependencies are pinned in `requirements.txt`:

- `requests>=2.31.0`: HTTP client for API calls
- `tenacity>=8.2.3`: Retry logic with exponential backoff
- `pydantic>=2.5.3`: Data validation
- `pydantic-settings>=2.1.0`: Configuration management
- `pandas>=2.1.4`: Data transformation
- `google-cloud-bigquery>=3.14.1`: BigQuery client
- `python-dotenv>=1.0.0`: Environment variable loading
- `pytest>=7.4.4`: Testing framework
- `pytest-cov>=4.1.0`: Test coverage reporting

## Edge Cases Handled

| Edge Case | Handling Strategy |
|-----------|-------------------|
| API Schema Drift | Validate response structure, fail loudly on unknown fields |
| Empty API Response | Check `len(data) == 0`, log warning, exit gracefully |
| Partial Data (Null Fields) | Keep as NULL in BigQuery, do not invent defaults |
| Duplicate Runs | Use `WRITE_TRUNCATE` on partition for idempotency |
| BigQuery Quota Hit | Transform in Python before loading to minimize query costs |
| Data Type Mismatch | Use `pd.to_numeric(..., errors='coerce')` for graceful conversion |
| Timezone Issues | Store everything as UTC, handle display conversion in SQL |
| API Rate Limit (429) | Exponential backoff with tenacity, respect `Retry-After` header |
| Network Timeout | Explicit `timeout=(connect=5, read=30)`, retry like 5xx errors |

## Testing

### Unit Tests

- `tests/test_transform.py`: Test flattening, cleansing, and derived field calculations
- `tests/test_fetch.py`: Test API error handling and retry logic
- `tests/test_load.py`: Test BigQuery schema and table creation

### Running Tests

```bash
# All tests
pytest tests/ -v

# Specific test file
pytest tests/test_transform.py -v

# With coverage
pytest tests/ --cov=. --cov-report=html
```

## What I Would Add With More Time

1. **Data Quality Framework:** Great Expectations or Soda Core for automated validation
2. **Incremental Loading:** Only fetch coins that changed since last run
3. **Historical Backfill:** Load past data for trend analysis
4. **Dashboard:** Looker Studio or Metabase visualization
5. **Integration Tests:** End-to-end tests with test BigQuery table
6. **CI/CD Pipeline:** GitHub Actions for automated testing and deployment
7. **Prometheus Metrics:** Track pipeline duration, row counts, error rates
8. **Slack Notifications:** Alert on pipeline success/failure
9. **Async API Fetching:** Use `httpx` with `asyncio` for concurrent requests
10. **Data Lineage:** Track data flow from API to warehouse
