-- Presentation queries: public curriculum data only; no application writes.
-- Run each SELECT separately in Adminer, or run this whole transaction.
BEGIN READ ONLY;

-- 1. Exact counts: course editions are not the number of currently offered majors.
SELECT 'courses' AS table_name, count(*) AS rows FROM public.courses
UNION ALL SELECT 'course_documents', count(*) FROM public.course_documents
UNION ALL SELECT 'course_chunks', count(*) FROM public.course_chunks;

-- 2. Course catalogue, including distinct editions.
SELECT id, title, is_active
FROM public.courses
ORDER BY title
LIMIT 30;

-- 3. Documents belonging to mathematics, with actual file locations.
SELECT c.title, d.id AS document_id, d.original_filename, d.storage_path,
       d.page_count, d.extraction_status
FROM public.course_documents d
JOIN public.courses c ON c.id = d.course_id
WHERE c.title LIKE '%คณิตศาสตร์%'
ORDER BY c.title DESC, d.original_filename
LIMIT 10;

-- 4. Follow one document to its text chunks; avoid printing the full vector.
WITH selected_document AS (
    SELECT d.id
    FROM public.course_documents d
    JOIN public.courses c ON c.id = d.course_id
    WHERE c.title LIKE '%คณิตศาสตร์%'
    ORDER BY c.title DESC, d.original_filename
    LIMIT 1
)
SELECT c.title, d.original_filename, k.page_number, k.chunk_index,
       left(k.content, 700) AS content_excerpt,
       vector_dims(k.embedding) AS embedding_dimensions
FROM public.course_chunks k
JOIN public.course_documents d ON d.id = k.document_id
JOIN public.courses c ON c.id = k.course_id
WHERE k.document_id IN (SELECT id FROM selected_document)
ORDER BY k.chunk_index
LIMIT 5;

COMMIT;
