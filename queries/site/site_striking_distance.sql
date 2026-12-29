-- Queries with 100 impressions or more and an average position of more than 10 and up to 20, with the most
-- impressions first.
-- It's an average, so a query at 12 may have been on page one some of the time.
-- Anonymised queries aren't in here, so this adds up to less than your total.
WITH totals AS (
  SELECT query,
         SUM(impressions) AS impressions,
         SUM(clicks) AS clicks,
         1.0*SUM(clicks)/NULLIF(SUM(impressions),0) AS ctr,
         SUM(sum_top_position)/NULLIF(SUM(impressions),0)+1 AS avg_position
  FROM searchdata_site_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
    AND search_type = 'WEB'
    AND is_anonymized_query = FALSE
  GROUP BY query
)
SELECT query, impressions, clicks, ROUND(ctr, 4) AS ctr, ROUND(avg_position, 2) AS avg_position
FROM totals
WHERE avg_position > 10
  AND avg_position <= 20
  AND impressions >= 100
ORDER BY impressions DESC
LIMIT 100;
