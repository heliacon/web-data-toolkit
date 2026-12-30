-- New or lost clicks by page: the pages that got clicks in only one of two periods.
-- New means clicks only in the later period and lost means clicks only in the earlier one. It doesn't mean the
-- page was published or removed, so check the impressions first.
-- You get up to 100 of each.
-- Edit the two date ranges, which each appear twice, and the outer range as well.
WITH by_page AS (
  SELECT url,
         SUM(CASE WHEN data_date BETWEEN '2026-09-01' AND '2026-09-30' THEN clicks ELSE 0 END) AS clicks_now,
         SUM(CASE WHEN data_date BETWEEN '2026-08-01' AND '2026-08-31' THEN clicks ELSE 0 END) AS clicks_prev,
         SUM(CASE WHEN data_date BETWEEN '2026-09-01' AND '2026-09-30' THEN impressions ELSE 0 END) AS impressions_now,
         SUM(CASE WHEN data_date BETWEEN '2026-08-01' AND '2026-08-31' THEN impressions ELSE 0 END) AS impressions_prev
  FROM searchdata_url_impression
  WHERE site_url = 'sc-domain:example.com'
    AND data_date BETWEEN '2026-08-01' AND '2026-09-30'
    AND search_type = 'WEB'
  GROUP BY url
),
changed AS (
  SELECT CASE WHEN clicks_prev = 0 THEN 'new' ELSE 'lost' END AS status,
         url, clicks_now, clicks_prev, impressions_now, impressions_prev
  FROM by_page
  WHERE (clicks_now > 0 AND clicks_prev = 0)
     OR (clicks_now = 0 AND clicks_prev > 0)
),
-- New and lost each have their own limit, so a long list of one doesn't push the other out.
ranked AS (
  SELECT changed.*,
         ROW_NUMBER() OVER (PARTITION BY status ORDER BY clicks_now + clicks_prev DESC, url) AS place
  FROM changed
)
SELECT status, url, clicks_now, clicks_prev, impressions_now, impressions_prev
FROM ranked
WHERE place <= 100
ORDER BY status, place;
