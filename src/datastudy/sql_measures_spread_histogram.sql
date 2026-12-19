SELECT CASE WHEN b < {bins} THEN b ELSE -1 END AS bin,
       count(*)                                AS n
FROM (SELECT CAST(round((ask_0_price - bid_0_price) / 0.01) AS BIGINT) // {bin_ticks} AS b
      FROM book)
GROUP BY 1 ORDER BY 1
