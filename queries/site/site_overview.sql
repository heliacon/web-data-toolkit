-- Total clicks, impressions, CTR and average position for a property.
-- The BigQuery export has the rows for anonymised queries. An API pull leaves them out, so its totals are lower
-- than the chart in Search Console.
-- avg_position is for the impressions with a known position, and position_known_pct says how many of them that is.
-- Edit the site_url value and the date range.
SELECT SUM(clicks) AS clicks,
       SUM(impressions) AS impressions,
       ROUND(1.0*SUM(clicks)/NULLIF(SUM(impressions),0), 4) AS ctr,
       ROUND(SUM(sum_top_position)/NULLIF(SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END),0)+1, 2) AS avg_position,
       ROUND(100.0*SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END)/NULLIF(SUM(impressions),0), 1) AS position_known_pct
FROM searchdata_site_impression
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
  AND search_type = 'WEB';
