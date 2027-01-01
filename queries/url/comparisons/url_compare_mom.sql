-- Clicks, impressions and position for one page or folder in two months that you choose.
-- Clicks and impressions are totals, so divide them by days_now and days_prev when the months have different lengths.
-- Average position is an average already.
-- days_now and days_prev are the days that have data for the property. If a period has fewer than you asked for, its
-- totals are too low.
-- The positions are for the impressions with a known position. position_known_pct_now and position_known_pct_prev say how
-- many of them that is.
-- Edit the url pattern and the two date ranges, which each appear twice.
WITH current_period AS (
  SELECT SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_position) AS position_sum,
         SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END) AS impressions_placed
  FROM searchdata_url_impression
  WHERE site_url = 'sc-domain:example.com'
    AND search_type = 'WEB'
    AND url LIKE 'https://example.com/blog/%'
    AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
),
previous_period AS (
  SELECT SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_position) AS position_sum,
         SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END) AS impressions_placed
  FROM searchdata_url_impression
  WHERE site_url = 'sc-domain:example.com'
    AND search_type = 'WEB'
    AND url LIKE 'https://example.com/blog/%'
    AND data_date BETWEEN '2026-08-01' AND '2026-08-31'
),
-- The days of each period that have data for this property and search type.
coverage AS (
  SELECT
    (SELECT COUNT(DISTINCT data_date)
     FROM searchdata_url_impression
     WHERE site_url = 'sc-domain:example.com'
       AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
       AND search_type = 'WEB') AS days_now,
    (SELECT COUNT(DISTINCT data_date)
     FROM searchdata_url_impression
     WHERE site_url = 'sc-domain:example.com'
       AND data_date BETWEEN '2026-08-01' AND '2026-08-31'
       AND search_type = 'WEB') AS days_prev
)
SELECT current_period.clicks AS clicks_now,
       previous_period.clicks AS clicks_prev,
       current_period.clicks - previous_period.clicks AS clicks_change,
       ROUND(100.0*(current_period.clicks - previous_period.clicks)/NULLIF(previous_period.clicks,0), 1) AS clicks_pct,
       current_period.impressions AS impressions_now,
       previous_period.impressions AS impressions_prev,
       ROUND(100.0*(current_period.impressions - previous_period.impressions)/NULLIF(previous_period.impressions,0), 1) AS impressions_pct,
       ROUND(current_period.position_sum/NULLIF(current_period.impressions_placed,0)+1, 2) AS position_now,
       ROUND(previous_period.position_sum/NULLIF(previous_period.impressions_placed,0)+1, 2) AS position_prev,
       ROUND(100.0*current_period.impressions_placed/NULLIF(current_period.impressions,0), 1) AS position_known_pct_now,
       ROUND(100.0*previous_period.impressions_placed/NULLIF(previous_period.impressions,0), 1) AS position_known_pct_prev,
       coverage.days_now AS days_now,
       coverage.days_prev AS days_prev
FROM current_period, previous_period, coverage;
