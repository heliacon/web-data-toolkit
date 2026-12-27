-- Clicks, impressions, CTR and position by week for a page or folder.
-- Edit the url pattern.
-- Weeks start on Monday, even across New Year. Search Console starts its weeks on Sunday so the totals won't match.
-- The first and last week might be missing a few days.
-- For BigQuery, change DATE(data_date, '-6 days', 'weekday 1') to
-- DATE_TRUNC(data_date, WEEK(MONDAY)).
SELECT DATE(data_date, '-6 days', 'weekday 1') AS week_start,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions,
       ROUND(1.0*SUM(clicks)/NULLIF(SUM(impressions),0), 4) AS ctr,
       ROUND(SUM(sum_position)/NULLIF(SUM(impressions),0)+1, 2) AS avg_position
FROM searchdata_url_impression
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2024-01-01' AND '2026-09-30'
  AND search_type = 'WEB'
  AND url LIKE 'https://example.com/blog/%'
GROUP BY 1
ORDER BY 1;
