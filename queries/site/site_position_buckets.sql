-- Queries grouped by average position, in four bands: 1 to 3, up to 10, up to 20 and past 20.
-- A query with no known position has a band of its own. position_known_pct is how many of the impressions have one.
-- A band starts right after the one before, so a query at 10.5 is in the third one.
SELECT CASE
         WHEN avg_position IS NULL THEN '5 (position not known)'
         WHEN avg_position <= 3 THEN '1 (3 or less)'
         WHEN avg_position <= 10 THEN '2 (more than 3, up to 10)'
         WHEN avg_position <= 20 THEN '3 (more than 10, up to 20)'
         ELSE '4 (more than 20)'
       END AS bucket,
       COUNT(*) AS queries,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions,
       ROUND(100.0*SUM(impressions_placed)/NULLIF(SUM(impressions),0), 1) AS position_known_pct
FROM (
  -- The average position of each query. The outer query puts each average in a band.
  SELECT query,
         SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_top_position)/NULLIF(SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END),0)+1 AS avg_position,
         SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END) AS impressions_placed
  FROM searchdata_site_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
    AND search_type = 'WEB'
    AND is_anonymized_query = FALSE
  GROUP BY query
)
GROUP BY bucket
ORDER BY bucket;
