SELECT CAST(floor((bid_0_price + ask_0_price) / 2 / {bin_usd}) AS BIGINT) AS band,
       count(*)                                                          AS n
FROM book
GROUP BY band ORDER BY band
