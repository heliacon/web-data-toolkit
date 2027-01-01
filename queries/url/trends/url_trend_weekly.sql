-- Totals for each week for one page or folder.
-- Weeks start on Monday and Search Console starts its own on Sunday, so the totals won't match. The first and last
-- week might be missing a few days.
-- avg_position is for the impressions with a known position, and position_known_pct says how many of them that is.
-- Edit the url pattern to match your site.
-- For BigQuery, change DATE(data_date, '-6 days', 'weekday 1') to DATE_TRUNC(data_date, WEEK(MONDAY)).
SELECT DATE(data_date, '-6 days', 'weekday 1') AS week_start,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions,
       ROUND(1.0*SUM(clicks)/NULLIF(SUM(impressions),0), 4) AS ctr,
       ROUND(SUM(sum_position)/NULLIF(SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END),0)+1, 2) AS avg_position,
       ROUND(100.0*SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END)/NULLIF(SUM(impressions),0), 1) AS position_known_pct
FROM searchdata_url_impression
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2024-01-01' AND '2026-09-30'
  AND search_type = 'WEB'
  AND url LIKE 'https://example.com/blog/%'
GROUP BY 1
ORDER BY 1;
