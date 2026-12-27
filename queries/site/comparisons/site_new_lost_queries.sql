-- The queries that started or stopped getting clicks between two periods.
-- A query is new if it has clicks now and had none before, even if people were already seeing it. Lost is the
-- other way round. The impression columns show you whether it's still turning up in search.
-- Anonymised queries aren't in here, so this adds up to less than your total.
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
