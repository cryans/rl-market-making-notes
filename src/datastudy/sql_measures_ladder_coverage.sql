WITH u AS (UNPIVOT (SELECT row_number() OVER ()            AS rn,
                           (bid_0_price + ask_0_price) / 2 AS mid,
                           bid_{last}_price                AS bid_last,
                           ask_{last}_price                AS ask_last,
                           COLUMNS('(bid|ask)_[0-9]+_size$')
                    FROM book)
           ON COLUMNS('(bid|ask)_[0-9]+_size$') INTO NAME col VALUE size),
     l AS (SELECT rn,
                  any_value(mid)                     AS mid,
                  any_value(bid_last)                AS bid_last,
                  any_value(ask_last)                AS ask_last,
                  sum(size) FILTER (col LIKE 'bid%') AS bid_total,
                  sum(size) FILTER (col LIKE 'ask%') AS ask_total
           FROM u GROUP BY rn),
     s AS (SELECT least(bid_total, ask_total)           AS thin_total,
                  least(mid - bid_last, ask_last - mid) AS window_usd
           FROM l),
     n AS (SELECT count(*)            AS snapshots,
                  median(thin_total)  AS med_all,
                  median(window_usd)  AS med_window
           FROM s)
SELECT CAST(g.target AS DOUBLE)                  AS target_btc,
       count(s.thin_total)                       AS rows_short,
       100.0 * count(s.thin_total) / n.snapshots AS pct_short,
       median(s.thin_total)                      AS thin_side_median_btc,
       n.snapshots                               AS snapshots,
       n.med_all                                 AS thin_side_median_all_btc,
       n.med_window                              AS window_median_usd
FROM (VALUES ({t0}), ({t1}), ({t2})) AS g(target)
CROSS JOIN n
LEFT JOIN s ON s.thin_total < g.target
GROUP BY g.target, n.snapshots, n.med_all, n.med_window
ORDER BY g.target
