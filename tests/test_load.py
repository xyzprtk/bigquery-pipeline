"""Integration tests for the load module."""
import pytest
import pandas as pd
from datetime import date, datetime, timezone
from unittest.mock import Mock, patch, MagicMock
from load import get_bigquery_client, ensure_table_exists, load_to_bigquery, BQ_SCHEMA


@pytest.fixture
def sample_dataframe():
    """Create a sample DataFrame for testing."""
    return pd.DataFrame({
        "id": ["bitcoin", "ethereum"],
        "symbol": ["btc", "eth"],
        "name": ["Bitcoin", "Ethereum"],
        "snapshot_timestamp": [datetime.now(timezone.utc)] * 2,
        "snapshot_date": [date.today()] * 2,
        "current_price": [50000.0, 3000.0],
        "market_cap": [1e12, 3.6e11],
        "market_cap_rank": [1, 2],
        "volatility_flag": [False, False],
        "market_cap_tier": ["Large Cap", "Large Cap"],
        "price_to_ath_ratio": [0.7246, 0.625],
    })


def test_bq_schema_defined():
    """Test that BigQuery schema is properly defined."""
    assert len(BQ_SCHEMA) > 0
    assert all(hasattr(field, 'name') for field in BQ_SCHEMA)
    assert all(hasattr(field, 'field_type') for field in BQ_SCHEMA)


def test_schema_contains_required_fields():
    """Test that schema contains all required fields."""
    field_names = [field.name for field in BQ_SCHEMA]
    
    required_fields = [
        "id", "symbol", "name", "snapshot_timestamp", "snapshot_date",
        "current_price", "market_cap", "volatility_flag", "market_cap_tier"
    ]
    
    for field in required_fields:
        assert field in field_names, f"Missing required field: {field}"


@patch('load.bigquery.Client')
def test_get_bigquery_client(mock_client_class):
    """Test BigQuery client initialization."""
    mock_client = Mock()
    mock_client_class.return_value = mock_client
    
    client = get_bigquery_client()
    assert client is not None
    mock_client_class.assert_called_once()


@patch('load.bigquery.Client')
def test_ensure_table_exists_already_exists(mock_client_class):
    """Test table existence check when table exists."""
    mock_client = Mock()
    mock_client.get_table.return_value = Mock()
    mock_client_class.return_value = mock_client
    
    ensure_table_exists(mock_client)
    mock_client.get_table.assert_called_once()
    mock_client.create_table.assert_not_called()


@patch('load.bigquery.Client')
def test_ensure_table_exists_creates_table(mock_client_class):
    """Test table creation when table doesn't exist."""
    mock_client = Mock()
    mock_client.get_table.side_effect = Exception("Not found")
    mock_client.create_table.return_value = Mock()
    mock_client_class.return_value = mock_client
    
    ensure_table_exists(mock_client)
    mock_client.create_table.assert_called_once()
