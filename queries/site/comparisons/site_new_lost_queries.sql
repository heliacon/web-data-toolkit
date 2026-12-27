-- The new queries and the lost queries between two periods, by clicks.
-- A new query has clicks now and no clicks before: it had no impressions before or
-- impressions with no clicks. A lost query is the opposite. The impression columns
-- show if the query is still seen.
-- Edit the two date ranges. Each appears twice. Also edit the outer date range.
-- Anonymised queries are left out, so this adds up to less than your total.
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
-- Each group has its own limit, so a long list of one group cannot hide the other.
ranked AS (
  SELECT changed.*,
         ROW_NUMBER() OVER (PARTITION BY status ORDER BY clicks_now + clicks_prev DESC, query) AS place
  FROM changed
)
SELECT status, query, clicks_now, clicks_prev, impressions_now, impressions_prev
FROM ranked
WHERE place <= 100
ORDER BY status, place;
