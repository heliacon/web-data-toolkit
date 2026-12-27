-- Totals for web, image, video, news, Discover and Google News.
-- There's no search_type filter here because the point is to see them side by side.
-- The API pull doesn't fill in Discover or Google News on this table but the BigQuery export does. Neither has a
-- position, so avg_position is empty for them.
SELECT search_type,
       SUM(clicks) AS clicks,
       SUM(impressions) AS impressions,
       ROUND(1.0*SUM(clicks)/NULLIF(SUM(impressions),0), 4) AS ctr,
       CASE WHEN search_type NOT IN ('DISCOVER', 'GOOGLE_NEWS')
            THEN ROUND(SUM(sum_top_position)/NULLIF(SUM(impressions),0)+1, 2) END AS avg_position
FROM searchdata_site_impression
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
GROUP BY search_type
ORDER BY clicks DESC;
