WITH r AS (SELECT * FROM book LIMIT 1 OFFSET {row}),
     mid AS (SELECT (bid_0_price + ask_0_price) / 2 AS m FROM r),
     sz AS (UNPIVOT r ON COLUMNS('(bid|ask)_[0-9]+_size$')  INTO NAME col VALUE size),
     px AS (UNPIVOT r ON COLUMNS('(bid|ask)_[0-9]+_price$') INTO NAME col VALUE price),
     lv AS (SELECT regexp_extract(col, '(bid|ask)_([0-9]+)_size', 1)  AS side,
                   CAST(regexp_extract(col, '(bid|ask)_([0-9]+)_size', 2)  AS INTEGER) AS lvl,
                   size FROM sz),
     lp AS (SELECT regexp_extract(col, '(bid|ask)_([0-9]+)_price', 1) AS side,
                   CAST(regexp_extract(col, '(bid|ask)_([0-9]+)_price', 2) AS INTEGER) AS lvl,
                   price FROM px),
     curve AS (SELECT lv.side, lv.lvl, lp.price,
                      sum(lv.size) OVER (PARTITION BY lv.side ORDER BY lv.lvl) AS cum
               FROM lv JOIN lp USING (side, lvl))
SELECT side,
       (SELECT m FROM mid) AS mid,
       min(CASE WHEN cum >= {t0} THEN abs(price - (SELECT m FROM mid)) END) AS "d0",
       min(CASE WHEN cum >= {t1} THEN abs(price - (SELECT m FROM mid)) END) AS "d1",
       min(CASE WHEN cum >= {t2} THEN abs(price - (SELECT m FROM mid)) END) AS "d2"
FROM curve GROUP BY side ORDER BY side
