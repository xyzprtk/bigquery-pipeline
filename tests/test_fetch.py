"""Unit tests for the fetch module."""
import pytest
from unittest.mock import Mock, patch
import requests
from fetch import fetch_page, APIError, RateLimitError, ClientError


@pytest.fixture
def mock_response():
    """Create a mock response object."""
    response = Mock()
    response.status_code = 200
    response.json.return_value = [
        {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin"},
        {"id": "ethereum", "symbol": "eth", "name": "Ethereum"}
    ]
    response.headers = {}
    return response


@pytest.fixture(autouse=True)
def disable_retries():
    """Disable retries for all tests to avoid exponential backoff delays."""
    from tenacity import stop_after_attempt
    with patch.object(fetch_page.retry, 'stop', stop_after_attempt(1)):
        yield


def test_fetch_page_success(mock_response):
    """Test successful API fetch."""
    with patch('fetch.requests.get', return_value=mock_response):
        data = fetch_page(1)
        assert len(data) == 2
        assert data[0]["id"] == "bitcoin"


def test_fetch_page_rate_limit():
    """Test rate limit error handling."""
    mock_response = Mock()
    mock_response.status_code = 429
    mock_response.headers = {"Retry-After": "60"}
    mock_response.text = "Rate limited"
    
    with patch('fetch.requests.get', return_value=mock_response):
        with pytest.raises(RateLimitError):
            fetch_page(1)


def test_fetch_page_client_error():
    """Test client error (4xx) handling."""
    mock_response = Mock()
    mock_response.status_code = 400
    mock_response.text = "Bad request"
    
    with patch('fetch.requests.get', return_value=mock_response):
        with pytest.raises(ClientError):
            fetch_page(1)


def test_fetch_page_server_error():
    """Test server error (5xx) handling."""
    mock_response = Mock()
    mock_response.status_code = 500
    mock_response.text = "Internal server error"
    
    with patch('fetch.requests.get', return_value=mock_response):
        with pytest.raises(APIError):
            fetch_page(1)


def test_fetch_page_timeout():
    """Test timeout handling."""
    with patch('fetch.requests.get', side_effect=requests.exceptions.Timeout):
        with pytest.raises(requests.exceptions.Timeout):
            fetch_page(1)
