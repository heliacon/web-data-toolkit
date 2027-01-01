-- Clicks, impressions and position for two months that you choose.
-- Clicks and impressions are totals, so divide them by days_now and days_prev when the months have different lengths.
-- Average position is an average already.
-- days_now and days_prev are the days that have data. If a period has fewer than you asked for, its totals are too low.
-- The positions are for the impressions with a known position. position_known_pct_now and position_known_pct_prev say how
-- many of them that is.
-- Edit the two date ranges.
WITH current_period AS (
  SELECT SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_top_position) AS position_sum,
         SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END) AS impressions_placed,
         COUNT(DISTINCT data_date) AS days
  FROM searchdata_site_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
    AND search_type = 'WEB'
),
previous_period AS (
  SELECT SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_top_position) AS position_sum,
         SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END) AS impressions_placed,
         COUNT(DISTINCT data_date) AS days
  FROM searchdata_site_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-08-01' AND '2026-08-31'
    AND search_type = 'WEB'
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
       current_period.days AS days_now,
       previous_period.days AS days_prev
FROM current_period, previous_period;
