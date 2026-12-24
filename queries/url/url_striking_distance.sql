-- The page and query pairs at an average position of more than 10, up to 20, with
-- many impressions.
-- Edit the url pattern for your canonical host. This query removes the
-- anonymised-query rows.
WITH totals AS (
  SELECT url, query,
         SUM(impressions) AS impressions,
         SUM(clicks) AS clicks,
         1.0*SUM(clicks)/NULLIF(SUM(impressions),0) AS ctr,
         SUM(sum_position)/NULLIF(SUM(impressions),0)+1 AS avg_position
  FROM searchdata_url_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
    AND search_type = 'WEB'
    AND url LIKE 'https://example.com/blog/%'
    AND is_anonymized_query = FALSE
  GROUP BY url, query
)
SELECT url, query, impressions, clicks, ROUND(ctr, 4) AS ctr, ROUND(avg_position, 2) AS avg_position
FROM totals
WHERE avg_position > 10
  AND avg_position <= 20
  AND impressions >= 50
ORDER BY impressions DESC
LIMIT 100;
