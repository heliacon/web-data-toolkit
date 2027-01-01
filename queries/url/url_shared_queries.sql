-- Queries with 100 impressions or more, all pages together, where Google showed more than one of your pages.
-- You get 200 rows at most and the last query can be cut off, so look a query up by itself before you say you have
-- all of its pages.
-- That's often fine, for example a page and the section it's in. Check whether the pages answer the same thing and
-- whether you lost clicks when they swapped before you merge any.
-- Anonymised queries aren't in here, so this adds up to less than your total.
-- avg_position is for the impressions with a known position, and position_known_pct says how many of them that is.
WITH page_query AS (
  SELECT query, url,
         SUM(clicks) AS clicks,
         SUM(impressions) AS impressions,
         SUM(sum_position)/NULLIF(SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END),0)+1 AS avg_position,
         ROUND(100.0*SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END)/NULLIF(SUM(impressions),0), 1) AS position_known_pct
  FROM searchdata_url_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
    AND search_type = 'WEB'
    AND is_anonymized_query = FALSE
  GROUP BY query, url
),
shared AS (
  SELECT query
  FROM page_query
  GROUP BY query
  HAVING COUNT(*) > 1 AND SUM(impressions) >= 100
)
SELECT page_query.query,
       page_query.url,
       page_query.clicks,
       page_query.impressions,
       ROUND(page_query.avg_position, 2) AS avg_position,
       page_query.position_known_pct
FROM page_query
JOIN shared ON shared.query = page_query.query
ORDER BY page_query.query, page_query.impressions DESC
LIMIT 200;
