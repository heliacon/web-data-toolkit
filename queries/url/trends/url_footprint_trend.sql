-- How many different queries and pages you showed up for each month.
-- Anonymised queries can't be counted because there's no text, so they're left out of the query count. They're still
-- in the pages, clicks and impressions.
-- For BigQuery, change strftime to FORMAT_DATE('%Y-%m', data_date).
SELECT strftime('%Y-%m', data_date) AS year_month,
       COUNT(DISTINCT CASE WHEN is_anonymized_query = FALSE THEN NULLIF(query, '') END) AS queries,
       COUNT(DISTINCT NULLIF(url, '')) AS pages,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions
FROM searchdata_url_impression
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2024-01-01' AND '2026-09-30'
  AND search_type = 'WEB'
GROUP BY 1
ORDER BY 1;
