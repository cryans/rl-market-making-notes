WITH t AS (
  SELECT date_trunc('minute', to_timestamp(timestamp / 1e9) AT TIME ZONE 'UTC') AS minute,
         amount
  FROM trades
  WHERE timestamp >= 1664582400000000000 AND timestamp < 1664668800000000000),
     m AS (SELECT minute, sum(amount) AS vol, count(*) AS n FROM t GROUP BY minute)
SELECT count(*)                                     AS n_minutes,
       median(vol)                                  AS vol_median,
       avg(vol)                                     AS vol_mean,
       max(vol)                                     AS vol_max,
       strftime(arg_max(minute, vol), '%H:%M')      AS busiest_minute,
       min(n)                                       AS fewest_prints
FROM m
