-- The totals for each search type: WEB, IMAGE, VIDEO, NEWS, DISCOVER and GOOGLE_NEWS.
-- There is no search_type filter, so all the surfaces count.
-- The API pull gives no DISCOVER or GOOGLE_NEWS rows for this table. The BigQuery export has them.
-- Discover and Google News have no position, so avg_position is empty for them.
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
