-- Current structured metadata demonstration. No application writes.
BEGIN READ ONLY;

-- 1. Published dataset currently used by the structured serving path.
SELECT p.published_at, p.policy, p.parser_version,
       (SELECT count(*) FROM mko.v_live_values) AS live_values,
       (SELECT count(*) FROM mko.v_live_list_items) AS live_list_items
FROM mko.v_live_publication p;

-- 2. Same programme, different years: show value and provenance together.
SELECT course_title, field_key, COALESCE(value_text,value_int::text) AS value,
       source_filename, page_start, left(quote,180) AS source_excerpt, reviewed_by
FROM mko.v_live_values
WHERE course_title LIKE '%คณิตศาสตร์%'
  AND field_key IN ('edition_year','total_credits')
ORDER BY course_title,field_key;

-- 3. List coverage: admission exists but is not enabled for direct answers.
SELECT item_type, count(*) AS items, count(DISTINCT course_id) AS curricula
FROM mko.v_live_list_items
GROUP BY item_type ORDER BY item_type;

-- 4. Verification mechanisms: automatic and human are not both required per row.
SELECT field_key,count(*) AS values,
       count(*) FILTER (WHERE reviewed_by LIKE 'human:%') AS human,
       count(*) FILTER (WHERE reviewed_by LIKE 'auto:%') AS automatic
FROM mko.v_live_values
GROUP BY field_key ORDER BY field_key;

ROLLBACK;
