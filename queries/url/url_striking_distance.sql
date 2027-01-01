-- Pairs of page and query with 50 impressions or more and an average position of more than 10 and up to 20.
-- Anonymised queries aren't in here, so this adds up to less than your total.
-- avg_position is for the impressions with a known position, and position_known_pct says how many of them that is.
-- Edit the url pattern to match your site.
WITH totals AS (
  SELECT url, query,
         SUM(impressions) AS impressions,
         SUM(clicks) AS clicks,
         1.0*SUM(clicks)/NULLIF(SUM(impressions),0) AS ctr,
         SUM(sum_position)/NULLIF(SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END),0)+1 AS avg_position,
         ROUND(100.0*SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END)/NULLIF(SUM(impressions),0), 1) AS position_known_pct
  FROM searchdata_url_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
    AND search_type = 'WEB'
    AND url LIKE 'https://example.com/blog/%'
    AND is_anonymized_query = FALSE
  GROUP BY url, query
)
SELECT url, query, impressions, clicks, ROUND(ctr, 4) AS ctr, ROUND(avg_position, 2) AS avg_position, position_known_pct
FROM totals
WHERE avg_position > 10
  AND avg_position <= 20
  AND impressions >= 50
ORDER BY impressions DESC
LIMIT 100;
