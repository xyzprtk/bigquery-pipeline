-- Top 20 most volatile coins in the last 7 days
SELECT
    symbol,
    name,
    AVG(current_price) AS avg_price_usd,
    AVG(price_change_percentage_24h) AS avg_daily_change_pct,
    STDDEV(price_change_percentage_24h) AS volatility_stddev,
    COUNTIF(volatility_flag = TRUE) AS volatile_days,
    COUNT(*) AS total_days,
    SAFE_DIVIDE(COUNTIF(volatility_flag = TRUE), COUNT(*)) AS volatility_ratio
FROM `crypto_market.coin_snapshots`
WHERE snapshot_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY)
GROUP BY symbol, name
HAVING total_days >= 3  -- Only include coins with at least 3 days of data
ORDER BY volatility_stddev DESC
LIMIT 20;

/*
Sample Output:
| symbol | name       | avg_price_usd | avg_daily_change_pct | volatility_stddev | volatile_days | total_days | volatility_ratio |
|--------|------------|---------------|----------------------|-------------------|---------------|------------|------------------|
| PEPE   | Pepe       | 0.0000085     | 12.5                 | 15.2              | 5             | 7          | 0.71             |
| DOGE   | Dogecoin   | 0.085         | 8.3                  | 10.1              | 4             | 7          | 0.57             |
| SHIB   | Shiba Inu  | 0.0000092     | 7.1                  | 9.8               | 4             | 7          | 0.57             |
*/
