WITH u AS (UNPIVOT (SELECT row_number() OVER () AS rn,
                           COLUMNS('(bid|ask)_[0-9]+_size$')
                    FROM book)
           ON COLUMNS('(bid|ask)_[0-9]+_size$') INTO NAME col VALUE size)
SELECT sum(size) FILTER (col LIKE 'bid%') AS bid_total,
       sum(size) FILTER (col LIKE 'ask%') AS ask_total
FROM u GROUP BY rn ORDER BY rn
