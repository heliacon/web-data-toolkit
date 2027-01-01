-- Up to 100 queries with the largest absolute change in clicks between two periods, including the ones you only
-- see in one of them.
-- Use the same number of days in each period because these are totals.
-- Anonymised queries aren't in here, so this adds up to less than your total.
-- days_now and days_prev are the days that have data. If a period has none, you get one row with a note and no list,
-- because nothing can be compared. If it has fewer than you asked for, its totals are too low.
-- The positions are for the impressions with a known position. position_known_pct_now and position_known_pct_prev say how
-- many of them that is.
-- Edit the two date ranges, which each appear twice.
-- Implementation: two LEFT JOINs and a UNION ALL make a full outer join, so you also get the ones that only appear
-- in one period. The second part only keeps the rows missing from the current period, so nothing gets counted
-- twice.
WITH current_period AS (
  SELECT query,
         SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_top_position)/NULLIF(SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END),0)+1 AS avg_position,
         ROUND(100.0*SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END)/NULLIF(SUM(impressions),0), 1) AS position_known_pct
  FROM searchdata_site_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
    AND search_type = 'WEB'
    AND is_anonymized_query = FALSE
  GROUP BY query
),
previous_period AS (
  SELECT query,
         SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_top_position)/NULLIF(SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END),0)+1 AS avg_position,
         ROUND(100.0*SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END)/NULLIF(SUM(impressions),0), 1) AS position_known_pct
  FROM searchdata_site_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-08-02' AND '2026-08-31'
    AND search_type = 'WEB'
    AND is_anonymized_query = FALSE
  GROUP BY query
),
-- The days of each period that have data for this property and search type.
coverage AS (
  SELECT
    (SELECT COUNT(DISTINCT data_date)
     FROM searchdata_site_impression
     WHERE site_url = 'sc-domain:example.com'
       AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
       AND search_type = 'WEB') AS days_now,
    (SELECT COUNT(DISTINCT data_date)
     FROM searchdata_site_impression
     WHERE site_url = 'sc-domain:example.com'
       AND data_date BETWEEN '2026-08-02' AND '2026-08-31'
       AND search_type = 'WEB') AS days_prev
),
-- The second part only keeps the rows missing from the current period, so nothing gets counted twice.
movers AS (
  SELECT COALESCE(current_period.query, previous_period.query) AS query,
         COALESCE(current_period.clicks, 0) AS clicks_now,
         COALESCE(previous_period.clicks, 0) AS clicks_prev,
         COALESCE(current_period.clicks, 0) - COALESCE(previous_period.clicks, 0) AS clicks_change,
         ROUND(current_period.avg_position, 2) AS position_now,
         ROUND(previous_period.avg_position, 2) AS position_prev,
         current_period.position_known_pct AS position_known_pct_now,
         previous_period.position_known_pct AS position_known_pct_prev
  FROM current_period LEFT JOIN previous_period ON previous_period.query = current_period.query
  UNION ALL
  SELECT previous_period.query,
         COALESCE(current_period.clicks, 0),
         previous_period.clicks,
         COALESCE(current_period.clicks, 0) - previous_period.clicks,
         ROUND(current_period.avg_position, 2),
         ROUND(previous_period.avg_position, 2),
         current_period.position_known_pct,
         previous_period.position_known_pct
  FROM previous_period LEFT JOIN current_period ON current_period.query = previous_period.query
  WHERE current_period.query IS NULL
),
compared AS (
  SELECT movers.*, days_now, days_prev, '' AS note
  FROM movers CROSS JOIN coverage
  WHERE days_now > 0 AND days_prev > 0
  UNION ALL
  SELECT NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, days_now, days_prev,
         CASE WHEN days_now = 0 AND days_prev = 0 THEN 'no data in either period'
              WHEN days_now = 0 THEN 'no data in the current period'
              ELSE 'no data in the previous period' END
  FROM coverage
  WHERE days_now = 0 OR days_prev = 0
)
SELECT * FROM compared
ORDER BY ABS(clicks_change) DESC
LIMIT 100;
