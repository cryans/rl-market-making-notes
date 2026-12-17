WITH m AS (SELECT timestamp AS ts, (bid_0_price + ask_0_price) / 2 AS mid
           FROM book ORDER BY ts),
     spread_ref AS (SELECT median(ask_0_price - bid_0_price) AS r FROM book)
SELECT count(*)                                                          AS windows,
       median(abs(b.mid - a.mid))                                        AS median,
       quantile_cont(abs(b.mid - a.mid), 0.90)                           AS p90,
       quantile_cont(abs(b.mid - a.mid), 0.99)                           AS p99,
       max(abs(b.mid - a.mid))                                           AS worst,
       100.0 * count(*) FILTER (abs(b.mid - a.mid) >= {ref}) / count(*) AS pct_ge_ref,
       {ref} AS ref
FROM m a
ASOF JOIN m b ON b.ts >= a.ts + CAST({seconds} AS BIGINT) * 1000000000
