# 4. Per-minute volume, and the two traps in it

**The question.** How much BTC trades each minute, and is any minute empty?

## The two traps — both of which bit on the first attempt

1. **Nine rows are stamped before the day.** They sit at `2022-09-30 23:59:59.989`:
   the partition is cut on a slightly different clock than `timestamp`. Without a
   filter you get **1,441** minutes in a one-day file, and a "fewest prints per
   minute" of **9**. Both implementations exclude them, and the fixture contains one
   such row on purpose.
2. **`to_timestamp()` renders in the session timezone.** Unpinned, the busiest minute
   comes out as **13:29** rather than 11:29. That is not a data error — it is a wrong
   answer, and it is the kind that survives review. `AT TIME ZONE 'UTC'` is not
   optional.

✓ `test_minute_volume_sql_is_right` · ✓ `test_minute_volume_python_is_right` — [the check](#the-check)

## SQL — `src/datastudy/sql_measures_minute_volume.sql`

```sql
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
```

`sql_measures_minute_volume.py` runs it as it stands and hands the row to `MinuteVolume`.

## Python — `src/datastudy/measures.py`

```python
def minute_volume(bins: MinuteBins) -> MinuteVolume:
    """BTC traded per minute over the day, and the busiest minute."""
    present = bins.present
    vol = bins.vol_btc
    busiest = int(np.argmax(vol))

    return MinuteVolume(
        n_minutes=int(present.sum()),
        vol_median_btc=float(np.median(vol[present])),
        vol_mean_btc=float(vol[present].mean()),
        vol_max_btc=float(vol.max()),
        busiest_minute=f"{busiest // 60:02d}:{busiest % 60:02d}",
        fewest_prints=int(bins.prints[present].min()),
    )
```

## The answer on the real day

| | |
| --- | ---: |
| Minutes | 1,440 — **none empty** |
| Volume median / mean | **96.5** / 115 BTC |
| Busiest | **11:29 UTC, 1,175 BTC in 13,856 prints** |
| Fewest prints in any minute | 446 |

## The check

Fixture: five prints inside the day — 0.1, 0.2, 0.3 BTC in the first minute and two
0.5s in the second — plus **one row stamped `2022-09-30 23:59:59.989` for 9 BTC**
that must be excluded. So: **2 minutes**, volumes `[0.6, 1.0]` → median **0.80**,
mean **0.80**, max **1.00**, busiest **00:01**, fewest prints **2**.

- `test_minute_volume_sql_is_right`, `test_minute_volume_python_is_right`
- `test_pre_day_rows_are_excluded` — if the 9 BTC row leaked in, the max would be
  10.0 and there would be three minutes
