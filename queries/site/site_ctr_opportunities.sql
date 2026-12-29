-- Queries with 100 impressions or more, an average position of 10 or better and a CTR under 5%.
-- Click rate drops as you go down the page, so compare queries at similar positions before you change anything.
-- Anonymised queries aren't in here, so this adds up to less than your total.
-- Edit the 5% to suit your site.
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
WHERE impressions >= 100
  AND avg_position <= 10
  AND ctr < 0.05
ORDER BY impressions DESC
LIMIT 100;
