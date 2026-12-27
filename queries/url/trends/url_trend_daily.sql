-- Clicks and impressions by day for a page or folder, with a 7-day average of clicks.
-- The average covers the last 7 rows. A day with no data doesn't get a row, so if there's a gap it reaches back further than a week.
-- Edit the url pattern to match your site.
SELECT data_date,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions,
       ROUND(AVG(SUM(clicks)) OVER (ORDER BY data_date
             ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS clicks_7day_avg
FROM searchdata_url_impression
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2024-01-01' AND '2026-09-30'
  AND search_type = 'WEB'
  AND url LIKE 'https://example.com/blog/%'
GROUP BY data_date
ORDER BY data_date;
