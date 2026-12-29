-- Queries that got clicks in only one of two periods.
-- New means clicks only in the later period and lost means clicks only in the earlier one. Either can have
-- impressions in both, so check those before you say a query has gone.
-- Anonymised queries aren't in here, so this adds up to less than your total.
-- You get up to 100 of each.
-- Edit the two date ranges, which each appear twice, and the outer range as well.
WITH by_query AS (
  SELECT query,
         SUM(CASE WHEN data_date BETWEEN '2026-09-01' AND '2026-09-30' THEN clicks ELSE 0 END) AS clicks_now,
         SUM(CASE WHEN data_date BETWEEN '2026-08-01' AND '2026-08-31' THEN clicks ELSE 0 END) AS clicks_prev,
         SUM(CASE WHEN data_date BETWEEN '2026-09-01' AND '2026-09-30' THEN impressions ELSE 0 END) AS impressions_now,
         SUM(CASE WHEN data_date BETWEEN '2026-08-01' AND '2026-08-31' THEN impressions ELSE 0 END) AS impressions_prev
  FROM searchdata_site_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-08-01' AND '2026-09-30'
    AND search_type = 'WEB'
    AND is_anonymized_query = FALSE
  GROUP BY query
),
changed AS (
  SELECT CASE WHEN clicks_prev = 0 THEN 'new' ELSE 'lost' END AS status,
         query, clicks_now, clicks_prev, impressions_now, impressions_prev
  FROM by_query
  WHERE (clicks_now > 0 AND clicks_prev = 0)
     OR (clicks_now = 0 AND clicks_prev > 0)
),
-- New and lost each have their own limit, so a long list of one doesn't push the other out.
ranked AS (
  SELECT changed.*,
         ROW_NUMBER() OVER (PARTITION BY status ORDER BY clicks_now + clicks_prev DESC, query) AS place
  FROM changed
)
SELECT status, query, clicks_now, clicks_prev, impressions_now, impressions_prev
FROM ranked
WHERE place <= 100
ORDER BY status, place;
