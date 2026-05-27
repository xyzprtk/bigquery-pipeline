-- Distribution of coins by market cap tier (latest snapshot)
SELECT
    market_cap_tier,
    COUNT(*) AS coin_count,
    SUM(market_cap) AS total_market_cap_usd,
    AVG(market_cap) AS avg_market_cap_usd,
    AVG(price_change_percentage_24h) AS avg_daily_change_pct,
    COUNTIF(volatility_flag = TRUE) AS volatile_coins
FROM `crypto_market.coin_snapshots`
WHERE snapshot_date = CURRENT_DATE()
GROUP BY market_cap_tier
ORDER BY
    CASE market_cap_tier
        WHEN 'Large Cap' THEN 1
        WHEN 'Mid Cap' THEN 2
        WHEN 'Small Cap' THEN 3
        WHEN 'Micro Cap' THEN 4
        ELSE 5
    END;

/*
Sample Output:
| market_cap_tier | coin_count | total_market_cap_usd | avg_market_cap_usd | avg_daily_change_pct | volatile_coins |
|-----------------|------------|----------------------|--------------------|----------------------|----------------|
| Large Cap       | 15         | 2.5e12               | 1.67e11            | 1.2                  | 2              |
| Mid Cap         | 85         | 1.2e12               | 1.41e10            | 2.5                  | 12             |
| Small Cap       | 150        | 4.5e11               | 3.0e9              | 3.8                  | 28             |
| Micro Cap       | 50         | 2.5e10               | 5.0e8              | 5.1                  | 15             |
*/
