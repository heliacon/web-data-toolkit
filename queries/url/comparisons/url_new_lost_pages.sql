-- New or lost clicks by page: the pages that got clicks in only one of two periods.
-- New means clicks only in the later period and lost means clicks only in the earlier one. It doesn't mean the
-- page was published or removed, so check the impressions first.
-- You get up to 100 of each.
-- days_now and days_prev are the days that have data. If a period has none, you get one row with a note and no list,
-- because nothing can be compared. If it has fewer than you asked for, its totals are too low.
-- Edit the two date ranges, which each appear three times, and the outer range as well.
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
-- The days of each period that have data for this property and search type.
coverage AS (
  SELECT
    (SELECT COUNT(DISTINCT data_date)
     FROM searchdata_url_impression
     WHERE site_url = 'sc-domain:example.com'
       AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
       AND search_type = 'WEB') AS days_now,
    (SELECT COUNT(DISTINCT data_date)
     FROM searchdata_url_impression
     WHERE site_url = 'sc-domain:example.com'
       AND data_date BETWEEN '2026-08-01' AND '2026-08-31'
       AND search_type = 'WEB') AS days_prev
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
),
listed AS (
  SELECT status, place, url, clicks_now, clicks_prev, impressions_now, impressions_prev, days_now, days_prev, '' AS note
  FROM ranked CROSS JOIN coverage
  WHERE place <= 100 AND days_now > 0 AND days_prev > 0
  UNION ALL
  SELECT 'no data', 1, NULL, NULL, NULL, NULL, NULL, days_now, days_prev,
         CASE WHEN days_now = 0 AND days_prev = 0 THEN 'no data in either period'
              WHEN days_now = 0 THEN 'no data in the current period'
              ELSE 'no data in the previous period' END
  FROM coverage
  WHERE days_now = 0 OR days_prev = 0
)
SELECT status, url, clicks_now, clicks_prev, impressions_now, impressions_prev, days_now, days_prev, note
FROM listed
ORDER BY status, place;
