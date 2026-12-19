SELECT count(*)                                                   AS snapshots,
       median(spread)                                             AS spread_median,
       avg(spread)                                                AS spread_mean,
       quantile_cont(spread, 0.90)                                AS spread_p90,
       quantile_cont(spread, 0.99)                                AS spread_p99,
       max(spread)                                                AS spread_max,
       100.0 * count(*) FILTER (spread <= 0.5) / count(*)         AS pct_le_half,
       avg(mid)                                                   AS mid_mean
FROM (SELECT (bid_0_price + ask_0_price) / 2 AS mid,
             ask_0_price - bid_0_price       AS spread
      FROM book)
