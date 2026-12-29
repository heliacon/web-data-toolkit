-- Clicks and impressions for each day for one page or folder, with a rolling average of clicks.
-- The click average covers the last 7 days that have data, so it reaches back further than a week if there's a
-- gap.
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
