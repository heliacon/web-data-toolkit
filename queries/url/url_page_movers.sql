-- Up to 100 pages with the biggest rise or fall in clicks between two periods, including the ones you only see in
-- one of them.
-- Use the same number of days in each period because these are totals.
-- Edit the two date ranges.
-- Implementation: two LEFT JOINs and a UNION ALL make a full outer join, so you also get the ones that only appear
-- in one period. The second part only keeps the rows missing from the current period, so nothing gets counted
-- twice.
WITH current_period AS (
  SELECT url,
         SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_position)/NULLIF(SUM(impressions),0)+1 AS avg_position
  FROM searchdata_url_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
    AND search_type = 'WEB'
  GROUP BY url
),
previous_period AS (
  SELECT url,
         SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_position)/NULLIF(SUM(impressions),0)+1 AS avg_position
  FROM searchdata_url_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-08-02' AND '2026-08-31'
    AND search_type = 'WEB'
  GROUP BY url
),
-- The second part only keeps the rows missing from the current period, so nothing gets counted twice.
movers AS (
  SELECT COALESCE(current_period.url, previous_period.url) AS url,
         COALESCE(current_period.clicks, 0) AS clicks_now,
         COALESCE(previous_period.clicks, 0) AS clicks_prev,
         COALESCE(current_period.clicks, 0) - COALESCE(previous_period.clicks, 0) AS clicks_change,
         ROUND(current_period.avg_position, 2) AS position_now,
         ROUND(previous_period.avg_position, 2) AS position_prev
  FROM current_period LEFT JOIN previous_period ON previous_period.url = current_period.url
  UNION ALL
  SELECT previous_period.url,
         COALESCE(current_period.clicks, 0),
         previous_period.clicks,
         COALESCE(current_period.clicks, 0) - previous_period.clicks,
         ROUND(current_period.avg_position, 2),
         ROUND(previous_period.avg_position, 2)
  FROM previous_period LEFT JOIN current_period ON current_period.url = previous_period.url
  WHERE current_period.url IS NULL
)
SELECT * FROM movers
ORDER BY ABS(clicks_change) DESC
LIMIT 100;
