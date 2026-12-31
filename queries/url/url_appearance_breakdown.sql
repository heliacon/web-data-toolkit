-- Clicks and impressions for some of the search appearances, such as rich results.
-- This only runs on the BigQuery export, because the local copy doesn't have the is_* columns.
-- One impression can count for several of them, so don't add them up.
-- Edit the list of is_* columns to add the ones you need.
SELECT
  SUM(CASE WHEN is_amp_top_stories THEN impressions ELSE 0 END) AS amp_top_stories_impressions,
  SUM(CASE WHEN is_amp_top_stories THEN clicks ELSE 0 END) AS amp_top_stories_clicks,
  SUM(CASE WHEN is_review_snippet THEN impressions ELSE 0 END) AS review_snippet_impressions,
  SUM(CASE WHEN is_review_snippet THEN clicks ELSE 0 END) AS review_snippet_clicks,
  SUM(CASE WHEN is_recipe_feature THEN impressions ELSE 0 END) AS recipe_feature_impressions,
  SUM(CASE WHEN is_recipe_feature THEN clicks ELSE 0 END) AS recipe_feature_clicks,
  SUM(CASE WHEN is_video THEN impressions ELSE 0 END) AS video_impressions,
  SUM(CASE WHEN is_video THEN clicks ELSE 0 END) AS video_clicks,
  SUM(CASE WHEN is_organic_shopping THEN impressions ELSE 0 END) AS organic_shopping_impressions,
  SUM(CASE WHEN is_organic_shopping THEN clicks ELSE 0 END) AS organic_shopping_clicks,
  SUM(impressions) AS total_impressions,
  SUM(clicks) AS total_clicks
FROM `your-project-id.searchconsole.searchdata_url_impression`
WHERE site_url = 'sc-domain:example.com'
  AND data_date BETWEEN '2026-09-01' AND '2026-09-30'
  AND search_type = 'WEB';
