-- Totals for web, image, video, news, Discover and Google News.
-- Discover and Google News have no position, so avg_position is empty for them. The API pull doesn't put them in
-- this table but the BigQuery export does.
-- avg_position is for the impressions with a known position, and position_known_pct says how many of them that is.
SELECT search_type,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions,
       ROUND(1.0*SUM(clicks)/NULLIF(SUM(impressions),0), 4) AS ctr,
       CASE WHEN search_type NOT IN ('DISCOVER', 'GOOGLE_NEWS')
            THEN ROUND(SUM(sum_top_position)/NULLIF(SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END),0)+1, 2) END AS avg_position,
       CASE WHEN search_type NOT IN ('DISCOVER', 'GOOGLE_NEWS')
            THEN ROUND(100.0*SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions ELSE 0 END)/NULLIF(SUM(impressions),0), 1) END AS position_known_pct
FROM searchdata_site_impression
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
GROUP BY search_type
ORDER BY clicks DESC;
