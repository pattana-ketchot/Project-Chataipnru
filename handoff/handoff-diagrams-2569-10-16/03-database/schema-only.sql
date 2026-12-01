--
-- PostgreSQL database dump
--

\restrict PmgS4AnFHm2UnfD5L1KFjb5GobQfkqXyoYPORUMfsNJwQjM04CJHg4Eh6iSGiwJ

-- Dumped from database version 16.15 (Debian 16.15-1.pgdg12+2)
-- Dumped by pg_dump version 16.15 (Debian 16.15-1.pgdg12+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: mko; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mko;


--
-- Name: web; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA web;


--
-- Name: citext; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS citext WITH SCHEMA public;


--
-- Name: pgcrypto; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;


--
-- Name: vector; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;


--
-- Name: check_evidence_quote(); Type: FUNCTION; Schema: mko; Owner: -
--

CREATE FUNCTION mko.check_evidence_quote() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    source TEXT;
BEGIN
    SELECT string_agg(text_clean, E'\n' ORDER BY page_number) INTO source
      FROM mko.document_pages
     WHERE document_id = NEW.document_id
       AND page_number BETWEEN NEW.page_start AND NEW.page_end;
    IF source IS NULL OR strpos(source, NEW.quote) = 0 THEN
        RAISE EXCEPTION 'evidence quote is not in document % pages %-%', NEW.document_id, NEW.page_start, NEW.page_end;
    END IF;
    RETURN NEW;
END;
$$;


--
-- Name: set_updated_at(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.set_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;


--
-- Name: sync_user_admin_flag(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.sync_user_admin_flag() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO 'pg_catalog', 'public'
    AS $$
BEGIN
    NEW.is_admin := (NEW.role = 'admin');
    RETURN NEW;
END;
$$;


--
-- Name: touch_updated_at(); Type: FUNCTION; Schema: web; Owner: -
--

CREATE FUNCTION web.touch_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: crawl_decisions; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.crawl_decisions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    crawl_source_id uuid NOT NULL,
    file_sha256 text NOT NULL,
    decision text NOT NULL,
    decided_by text NOT NULL,
    decided_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    note text,
    course_code text,
    course_title text,
    ingest_started_at timestamp with time zone,
    ingest_finished_at timestamp with time zone,
    ingest_error text,
    document_id uuid,
    superseded_at timestamp with time zone,
    superseded_by text,
    CONSTRAINT crawl_decisions_approve_has_course CHECK (((decision <> 'approve'::text) OR (course_code IS NOT NULL))),
    CONSTRAINT crawl_decisions_decided_by_check CHECK ((length(btrim(decided_by)) > 0)),
    CONSTRAINT crawl_decisions_decision_check CHECK ((decision = ANY (ARRAY['approve'::text, 'ignore'::text]))),
    CONSTRAINT crawl_decisions_file_sha256_check CHECK ((file_sha256 ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT crawl_decisions_finished_after_started CHECK (((ingest_finished_at IS NULL) OR (ingest_started_at IS NOT NULL))),
    CONSTRAINT crawl_decisions_only_approve_ingests CHECK (((decision = 'approve'::text) OR ((ingest_started_at IS NULL) AND (document_id IS NULL)))),
    CONSTRAINT crawl_decisions_supersede_complete CHECK (((superseded_at IS NULL) = (superseded_by IS NULL)))
);


--
-- Name: crawl_sources; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.crawl_sources (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    source_url text NOT NULL,
    page_url text,
    page_title text,
    link_text text,
    course_code text,
    course_label text,
    match_confidence text,
    match_score numeric(4,3),
    match_candidates jsonb DEFAULT '[]'::jsonb NOT NULL,
    needs_review boolean DEFAULT false NOT NULL,
    review_reason text,
    status text DEFAULT 'new'::text NOT NULL,
    last_checked_at timestamp with time zone,
    last_error text,
    error_count integer DEFAULT 0 NOT NULL,
    http_etag text,
    http_last_modified text,
    content_length bigint,
    file_sha256 text,
    previous_sha256 text,
    staging_path text,
    document_id uuid,
    approved_at timestamp with time zone,
    approved_by text,
    approval_note text,
    first_seen_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT crawl_sources_approval_complete CHECK (((approved_at IS NULL) = (approved_by IS NULL))),
    CONSTRAINT crawl_sources_content_length_check CHECK (((content_length IS NULL) OR (content_length >= 0))),
    CONSTRAINT crawl_sources_error_count_check CHECK ((error_count >= 0)),
    CONSTRAINT crawl_sources_file_sha256_check CHECK (((file_sha256 IS NULL) OR (file_sha256 ~ '^[0-9a-f]{64}$'::text))),
    CONSTRAINT crawl_sources_match_confidence_check CHECK (((match_confidence IS NULL) OR (match_confidence = ANY (ARRAY['high'::text, 'medium'::text, 'ambiguous'::text, 'unknown'::text])))),
    CONSTRAINT crawl_sources_match_score_check CHECK (((match_score IS NULL) OR ((match_score >= (0)::numeric) AND (match_score <= (1)::numeric)))),
    CONSTRAINT crawl_sources_previous_sha256_check CHECK (((previous_sha256 IS NULL) OR (previous_sha256 ~ '^[0-9a-f]{64}$'::text))),
    CONSTRAINT crawl_sources_staged_has_hash CHECK (((staging_path IS NULL) OR (file_sha256 IS NOT NULL))),
    CONSTRAINT crawl_sources_status_check CHECK ((status = ANY (ARRAY['new'::text, 'unchanged'::text, 'changed'::text, 'downloaded'::text, 'ingested'::text, 'ignored'::text, 'error'::text])))
);


--
-- Name: credit_groups; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.credit_groups (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    curriculum_id uuid NOT NULL,
    run_id uuid NOT NULL,
    parent_id uuid,
    seq smallint NOT NULL,
    name_th text NOT NULL,
    min_credits smallint,
    status text NOT NULL,
    reason text,
    evidence_id uuid NOT NULL,
    reviewed_by text,
    reviewed_at timestamp with time zone,
    CONSTRAINT credit_groups_status_check CHECK ((status = ANY (ARRAY['candidate'::text, 'needs_review'::text, 'verified'::text, 'rejected'::text])))
);


--
-- Name: curricula; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.curricula (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    course_id uuid NOT NULL,
    program_id uuid,
    edition_year_be smallint,
    revision_type text,
    template_type text,
    primary_document_id uuid,
    program_name_th text,
    program_name_en text,
    degree_name_th text,
    degree_name_en text,
    degree_abbr_th text,
    degree_abbr_en text,
    degree_level text,
    total_credits smallint,
    study_years numeric(3,1),
    language text,
    status text DEFAULT 'draft'::text NOT NULL,
    published_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT curricula_degree_level_check CHECK ((degree_level = ANY (ARRAY['bachelor'::text, 'master'::text, 'doctoral'::text]))),
    CONSTRAINT curricula_edition_year_be_check CHECK (((edition_year_be >= 2500) AND (edition_year_be <= 2700))),
    CONSTRAINT curricula_revision_type_check CHECK ((revision_type = ANY (ARRAY['new'::text, 'revised'::text]))),
    CONSTRAINT curricula_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'in_review'::text, 'published'::text]))),
    CONSTRAINT curricula_template_type_check CHECK ((template_type = ANY (ARRAY['tqf2'::text, 'std2565'::text, 'brief'::text, 'web_page'::text, 'unknown'::text]))),
    CONSTRAINT curricula_total_credits_check CHECK (((total_credits >= 1) AND (total_credits <= 400)))
);


--
-- Name: document_pages; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.document_pages (
    document_id uuid NOT NULL,
    page_number integer NOT NULL,
    text_raw text NOT NULL,
    text_clean text NOT NULL,
    text_source text NOT NULL,
    is_toc boolean DEFAULT false NOT NULL,
    encoding_suspect boolean DEFAULT false NOT NULL,
    text_sha256 text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT document_pages_page_number_check CHECK ((page_number >= 1)),
    CONSTRAINT document_pages_text_source_check CHECK ((text_source = ANY (ARRAY['text_layer'::text, 'ocr'::text, 'text_layer+ocr'::text, 'plain_text'::text])))
);


--
-- Name: document_sections; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.document_sections (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    run_id uuid NOT NULL,
    document_id uuid NOT NULL,
    section_key text NOT NULL,
    heading_text text,
    page_start integer NOT NULL,
    page_end integer NOT NULL,
    is_appendix boolean DEFAULT false NOT NULL,
    CONSTRAINT document_sections_check CHECK ((page_end >= page_start))
);


--
-- Name: evidence; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.evidence (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    run_id uuid NOT NULL,
    document_id uuid NOT NULL,
    page_start integer NOT NULL,
    page_end integer NOT NULL,
    section_id uuid,
    quote text NOT NULL,
    method text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT evidence_check CHECK ((page_end >= page_start)),
    CONSTRAINT evidence_method_check CHECK ((method = ANY (ARRAY['regex'::text, 'table_parser'::text, 'list_parser'::text, 'llm_span'::text, 'manual'::text]))),
    CONSTRAINT evidence_quote_check CHECK ((length(btrim(quote)) > 0))
);


--
-- Name: extraction_runs; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.extraction_runs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    document_id uuid NOT NULL,
    parser_version text NOT NULL,
    template_type text NOT NULL,
    status text DEFAULT 'running'::text NOT NULL,
    summary jsonb DEFAULT '{}'::jsonb NOT NULL,
    error text,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    finished_at timestamp with time zone,
    CONSTRAINT extraction_runs_status_check CHECK ((status = ANY (ARRAY['running'::text, 'done'::text, 'failed'::text]))),
    CONSTRAINT extraction_runs_template_type_check CHECK ((template_type = ANY (ARRAY['tqf2'::text, 'std2565'::text, 'brief'::text, 'web_page'::text, 'unknown'::text])))
);


--
-- Name: field_value_evidence; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.field_value_evidence (
    field_value_id uuid NOT NULL,
    evidence_id uuid NOT NULL
);


--
-- Name: field_values; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.field_values (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    curriculum_id uuid NOT NULL,
    run_id uuid NOT NULL,
    document_id uuid NOT NULL,
    field_key text NOT NULL,
    value_text text,
    value_int integer,
    status text NOT NULL,
    reason text,
    confidence numeric(4,3),
    evidence_id uuid,
    reviewed_by text,
    reviewed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT field_value_evidence_rule CHECK ((((status = ANY (ARRAY['not_found'::text, 'not_applicable'::text])) AND (value_text IS NULL) AND (value_int IS NULL) AND (evidence_id IS NULL)) OR ((status <> ALL (ARRAY['not_found'::text, 'not_applicable'::text])) AND (evidence_id IS NOT NULL) AND ((value_text IS NOT NULL) OR (value_int IS NOT NULL))))),
    CONSTRAINT field_value_verified_reviewer CHECK (((status <> 'verified'::text) OR (reviewed_by IS NOT NULL))),
    CONSTRAINT field_values_confidence_check CHECK (((confidence >= (0)::numeric) AND (confidence <= (1)::numeric))),
    CONSTRAINT field_values_status_check CHECK ((status = ANY (ARRAY['candidate'::text, 'needs_review'::text, 'verified'::text, 'rejected'::text, 'not_found'::text, 'not_applicable'::text])))
);


--
-- Name: learning_outcomes; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.learning_outcomes (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    curriculum_id uuid NOT NULL,
    run_id uuid NOT NULL,
    framework text NOT NULL,
    code text,
    parent_id uuid,
    seq smallint NOT NULL,
    text text NOT NULL,
    status text NOT NULL,
    reason text,
    evidence_id uuid NOT NULL,
    reviewed_by text,
    reviewed_at timestamp with time zone,
    CONSTRAINT learning_outcomes_framework_check CHECK ((framework = ANY (ARRAY['PLO'::text, 'SubPLO'::text, 'YLO'::text, 'TQF_domain'::text]))),
    CONSTRAINT learning_outcomes_status_check CHECK ((status = ANY (ARRAY['candidate'::text, 'needs_review'::text, 'verified'::text, 'rejected'::text])))
);


--
-- Name: list_items; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.list_items (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    curriculum_id uuid NOT NULL,
    run_id uuid NOT NULL,
    document_id uuid NOT NULL,
    item_type text NOT NULL,
    seq smallint NOT NULL,
    text text NOT NULL,
    status text NOT NULL,
    reason text,
    evidence_id uuid NOT NULL,
    reviewed_by text,
    reviewed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT list_item_verified_reviewer CHECK (((status <> 'verified'::text) OR (reviewed_by IS NOT NULL))),
    CONSTRAINT list_items_item_type_check CHECK ((item_type = ANY (ARRAY['philosophy'::text, 'objective'::text, 'career'::text, 'admission'::text]))),
    CONSTRAINT list_items_seq_check CHECK ((seq >= 1)),
    CONSTRAINT list_items_status_check CHECK ((status = ANY (ARRAY['candidate'::text, 'needs_review'::text, 'verified'::text, 'rejected'::text]))),
    CONSTRAINT list_items_text_check CHECK ((length(btrim(text)) > 0))
);


--
-- Name: programs; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.programs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name_th text NOT NULL,
    name_en text,
    degree_level text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT programs_degree_level_check CHECK ((degree_level = ANY (ARRAY['bachelor'::text, 'master'::text, 'doctoral'::text])))
);


--
-- Name: publications; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.publications (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    published_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    published_by text NOT NULL,
    policy text NOT NULL,
    parser_version text NOT NULL,
    summary jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT publications_policy_check CHECK ((policy = ANY (ARRAY['verified_any'::text, 'verified_human_only'::text]))),
    CONSTRAINT publications_published_by_check CHECK ((length(btrim(published_by)) > 0))
);


--
-- Name: published_list_items; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.published_list_items (
    publication_id uuid NOT NULL,
    course_id uuid NOT NULL,
    item_type text NOT NULL,
    seq smallint NOT NULL,
    text text NOT NULL,
    document_id uuid NOT NULL,
    source_filename text NOT NULL,
    page_start integer NOT NULL,
    page_end integer NOT NULL,
    reviewed_by text NOT NULL,
    CONSTRAINT published_list_items_check CHECK ((page_end >= page_start)),
    CONSTRAINT published_list_items_item_type_check CHECK ((item_type = ANY (ARRAY['objective'::text, 'career'::text, 'admission'::text]))),
    CONSTRAINT published_list_items_seq_check CHECK ((seq >= 1)),
    CONSTRAINT published_list_items_text_check CHECK ((length(btrim(text)) > 0))
);


--
-- Name: published_subject_prerequisites; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.published_subject_prerequisites (
    publication_id uuid NOT NULL,
    course_id uuid NOT NULL,
    subject_code text NOT NULL,
    prerequisite_code text NOT NULL,
    document_id uuid,
    source_filename text NOT NULL,
    page_start integer NOT NULL,
    page_end integer NOT NULL,
    quote text NOT NULL,
    reviewed_by text NOT NULL,
    CONSTRAINT published_subject_prerequisites_check CHECK ((subject_code <> prerequisite_code)),
    CONSTRAINT published_subject_prerequisites_page_end_check CHECK ((page_end >= 1)),
    CONSTRAINT published_subject_prerequisites_page_start_check CHECK ((page_start >= 1)),
    CONSTRAINT published_subject_prerequisites_quote_check CHECK ((length(btrim(quote)) > 0))
);


--
-- Name: published_subjects; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.published_subjects (
    publication_id uuid NOT NULL,
    course_id uuid NOT NULL,
    code text NOT NULL,
    name_th text,
    name_en text,
    credits smallint,
    hours_pattern text,
    requirement text NOT NULL,
    section text,
    category_path text[],
    document_id uuid,
    source_filename text NOT NULL,
    page_start integer NOT NULL,
    page_end integer NOT NULL,
    quote text NOT NULL,
    reviewed_by text NOT NULL,
    prereq_checked_page integer,
    CONSTRAINT published_subjects_check CHECK ((page_end >= page_start)),
    CONSTRAINT published_subjects_credits_check CHECK (((credits >= 0) AND (credits <= 60))),
    CONSTRAINT published_subjects_page_end_check CHECK ((page_end >= 1)),
    CONSTRAINT published_subjects_page_start_check CHECK ((page_start >= 1)),
    CONSTRAINT published_subjects_prereq_checked_page_check CHECK ((prereq_checked_page >= 1)),
    CONSTRAINT published_subjects_quote_check CHECK ((length(btrim(quote)) > 0)),
    CONSTRAINT published_subjects_requirement_check CHECK ((requirement = ANY (ARRAY['required'::text, 'elective'::text, 'choose_group'::text])))
);


--
-- Name: published_values; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.published_values (
    publication_id uuid NOT NULL,
    course_id uuid NOT NULL,
    field_key text NOT NULL,
    value_text text,
    value_int integer,
    document_id uuid NOT NULL,
    source_filename text NOT NULL,
    page_start integer NOT NULL,
    page_end integer NOT NULL,
    quote text NOT NULL,
    reviewed_by text NOT NULL,
    CONSTRAINT published_values_check CHECK (((value_text IS NOT NULL) OR (value_int IS NOT NULL))),
    CONSTRAINT published_values_check1 CHECK ((page_end >= page_start)),
    CONSTRAINT published_values_quote_check CHECK ((length(btrim(quote)) > 0))
);


--
-- Name: review_decisions; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.review_decisions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    document_id uuid NOT NULL,
    document_sha256 text NOT NULL,
    field_key text NOT NULL,
    value_key text NOT NULL,
    shown_value text,
    decision text NOT NULL,
    reviewer text NOT NULL,
    note text,
    decided_at timestamp with time zone DEFAULT now() NOT NULL,
    superseded_at timestamp with time zone,
    CONSTRAINT review_decisions_decision_check CHECK ((decision = ANY (ARRAY['verified'::text, 'rejected'::text]))),
    CONSTRAINT review_decisions_reviewer_check CHECK ((length(btrim(reviewer)) > 0))
);


--
-- Name: schema_migrations; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.schema_migrations (
    version text NOT NULL,
    applied_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: shadow_answers; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.shadow_answers (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    mode text NOT NULL,
    question text NOT NULL,
    interpreted_question text,
    has_history boolean DEFAULT false NOT NULL,
    intent_field text,
    route text NOT NULL,
    route_reason text NOT NULL,
    course_ids uuid[] DEFAULT '{}'::uuid[] NOT NULL,
    structured_status text NOT NULL,
    structured_answer text,
    facts jsonb DEFAULT '[]'::jsonb NOT NULL,
    publication_id uuid,
    served_status text,
    served_reply text,
    comparison text NOT NULL,
    comparison_detail jsonb DEFAULT '{}'::jsonb NOT NULL,
    latency_ms integer,
    CONSTRAINT shadow_answers_comparison_check CHECK ((comparison = ANY (ARRAY['agree'::text, 'partial'::text, 'disagree'::text, 'served_no_answer'::text, 'unclear'::text, 'not_compared'::text]))),
    CONSTRAINT shadow_answers_mode_check CHECK ((mode = ANY (ARRAY['shadow'::text, 'replay'::text]))),
    CONSTRAINT shadow_answers_route_check CHECK ((route = ANY (ARRAY['structured'::text, 'rag'::text]))),
    CONSTRAINT shadow_answers_structured_status_check CHECK ((structured_status = ANY (ARRAY['answered'::text, 'no_data'::text, 'not_applicable'::text])))
);


--
-- Name: subjects; Type: TABLE; Schema: mko; Owner: -
--

CREATE TABLE mko.subjects (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    curriculum_id uuid NOT NULL,
    run_id uuid NOT NULL,
    code text NOT NULL,
    name_th text,
    name_en text,
    credits smallint,
    hours_pattern text,
    lecture_hours smallint,
    practice_hours smallint,
    self_study_hours smallint,
    credit_group_id uuid,
    description_th text,
    description_en text,
    status text NOT NULL,
    reason text,
    listing_evidence_id uuid,
    description_evidence_id uuid,
    reviewed_by text,
    reviewed_at timestamp with time zone,
    CONSTRAINT subjects_check CHECK (((listing_evidence_id IS NOT NULL) OR (description_evidence_id IS NOT NULL))),
    CONSTRAINT subjects_status_check CHECK ((status = ANY (ARRAY['candidate'::text, 'needs_review'::text, 'verified'::text, 'rejected'::text])))
);


--
-- Name: v_crawl_pending; Type: VIEW; Schema: mko; Owner: -
--

CREATE VIEW mko.v_crawl_pending AS
 SELECT id,
    source_url,
    page_url,
    page_title,
    course_code,
    course_label,
    match_confidence,
    match_score,
    match_candidates,
    needs_review,
    review_reason,
    status,
    content_length,
    file_sha256,
    previous_sha256,
    staging_path,
    last_checked_at,
    first_seen_at
   FROM mko.crawl_sources
  WHERE ((status = ANY (ARRAY['new'::text, 'changed'::text, 'downloaded'::text, 'error'::text])) OR needs_review)
  ORDER BY needs_review DESC, last_checked_at DESC NULLS LAST;


--
-- Name: v_crawl_queue; Type: VIEW; Schema: mko; Owner: -
--

CREATE VIEW mko.v_crawl_queue AS
 SELECT id,
    source_url,
    page_url,
    page_title,
    link_text,
    course_code,
    course_label,
    match_confidence,
    match_score,
    match_candidates,
    needs_review,
    review_reason,
    status,
    content_length,
    file_sha256,
    previous_sha256,
    (staging_path IS NOT NULL) AS has_staged_file,
    last_checked_at,
    first_seen_at
   FROM mko.crawl_sources s
  WHERE (((status = ANY (ARRAY['new'::text, 'changed'::text, 'downloaded'::text, 'error'::text])) OR needs_review) AND (NOT (EXISTS ( SELECT 1
           FROM mko.crawl_decisions d
          WHERE ((d.crawl_source_id = s.id) AND (d.file_sha256 = s.file_sha256) AND (d.superseded_at IS NULL))))))
  ORDER BY needs_review DESC, last_checked_at DESC NULLS LAST;


--
-- Name: v_live_publication; Type: VIEW; Schema: mko; Owner: -
--

CREATE VIEW mko.v_live_publication AS
 SELECT id,
    published_at,
    published_by,
    policy,
    parser_version
   FROM mko.publications
  ORDER BY published_at DESC
 LIMIT 1;


--
-- Name: courses; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.courses (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    code text,
    title text NOT NULL,
    provider text,
    summary text,
    mode text,
    duration_weeks numeric,
    price numeric,
    currency text DEFAULT 'THB'::text,
    tags jsonb DEFAULT '[]'::jsonb NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: v_live_list_items; Type: VIEW; Schema: mko; Owner: -
--

CREATE VIEW mko.v_live_list_items AS
 SELECT i.publication_id,
    i.course_id,
    c.title AS course_title,
    i.item_type,
    i.seq,
    i.text,
    i.document_id,
    i.source_filename,
    i.page_start,
    i.page_end,
    i.reviewed_by
   FROM ((mko.published_list_items i
     JOIN mko.v_live_publication p ON ((p.id = i.publication_id)))
     JOIN public.courses c ON ((c.id = i.course_id)))
  WHERE c.is_active;


--
-- Name: v_live_subject_prerequisites; Type: VIEW; Schema: mko; Owner: -
--

CREATE VIEW mko.v_live_subject_prerequisites AS
 SELECT r.publication_id,
    r.course_id,
    c.title AS course_title,
    r.subject_code,
    r.prerequisite_code,
    s.name_th AS prerequisite_name_th,
    r.document_id,
    r.source_filename,
    r.page_start,
    r.page_end,
    r.quote,
    r.reviewed_by
   FROM (((mko.published_subject_prerequisites r
     JOIN mko.v_live_publication p ON ((p.id = r.publication_id)))
     JOIN public.courses c ON ((c.id = r.course_id)))
     LEFT JOIN mko.published_subjects s ON (((s.publication_id = r.publication_id) AND (s.course_id = r.course_id) AND (s.code = r.prerequisite_code))))
  WHERE c.is_active;


--
-- Name: v_live_subjects; Type: VIEW; Schema: mko; Owner: -
--

CREATE VIEW mko.v_live_subjects AS
 SELECT s.publication_id,
    s.course_id,
    c.title AS course_title,
    s.code,
    s.name_th,
    s.name_en,
    s.credits,
    s.hours_pattern,
    s.requirement,
    s.section,
    s.category_path,
    s.document_id,
    s.source_filename,
    s.page_start,
    s.page_end,
    s.quote,
    s.reviewed_by,
    s.prereq_checked_page
   FROM ((mko.published_subjects s
     JOIN mko.v_live_publication p ON ((p.id = s.publication_id)))
     JOIN public.courses c ON ((c.id = s.course_id)))
  WHERE c.is_active;


--
-- Name: v_live_values; Type: VIEW; Schema: mko; Owner: -
--

CREATE VIEW mko.v_live_values AS
 SELECT v.publication_id,
    v.course_id,
    c.title AS course_title,
    v.field_key,
    v.value_text,
    v.value_int,
    v.document_id,
    v.source_filename,
    v.page_start,
    v.page_end,
    v.quote,
    v.reviewed_by
   FROM ((mko.published_values v
     JOIN mko.v_live_publication p ON ((p.id = v.publication_id)))
     JOIN public.courses c ON ((c.id = v.course_id)))
  WHERE c.is_active;


--
-- Name: v_published_curricula; Type: VIEW; Schema: mko; Owner: -
--

CREATE VIEW mko.v_published_curricula AS
 SELECT id,
    course_id,
    program_id,
    edition_year_be,
    revision_type,
    template_type,
    primary_document_id,
    program_name_th,
    program_name_en,
    degree_name_th,
    degree_name_en,
    degree_abbr_th,
    degree_abbr_en,
    degree_level,
    total_credits,
    study_years,
    language,
    status,
    published_at,
    created_at,
    updated_at
   FROM mko.curricula
  WHERE (status = 'published'::text);


--
-- Name: v_published_field_values; Type: VIEW; Schema: mko; Owner: -
--

CREATE VIEW mko.v_published_field_values AS
 SELECT fv.id,
    fv.curriculum_id,
    fv.run_id,
    fv.document_id,
    fv.field_key,
    fv.value_text,
    fv.value_int,
    fv.status,
    fv.reason,
    fv.confidence,
    fv.evidence_id,
    fv.reviewed_by,
    fv.reviewed_at,
    fv.created_at
   FROM (mko.field_values fv
     JOIN mko.curricula c ON ((c.id = fv.curriculum_id)))
  WHERE ((c.status = 'published'::text) AND (fv.status = 'verified'::text));


--
-- Name: v_published_list_items; Type: VIEW; Schema: mko; Owner: -
--

CREATE VIEW mko.v_published_list_items AS
 SELECT li.id,
    li.curriculum_id,
    li.run_id,
    li.document_id,
    li.item_type,
    li.seq,
    li.text,
    li.status,
    li.reason,
    li.evidence_id,
    li.reviewed_by,
    li.reviewed_at,
    li.created_at
   FROM (mko.list_items li
     JOIN mko.curricula c ON ((c.id = li.curriculum_id)))
  WHERE ((c.status = 'published'::text) AND (li.status = 'verified'::text));


--
-- Name: auth_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_sessions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    token_hash text NOT NULL,
    user_agent text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone,
    CONSTRAINT auth_sessions_check CHECK ((expires_at > created_at))
);


--
-- Name: auth_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_tokens (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    purpose text NOT NULL,
    token_hash text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    used_at timestamp with time zone,
    CONSTRAINT auth_tokens_check CHECK ((expires_at > created_at)),
    CONSTRAINT auth_tokens_purpose_check CHECK ((purpose = ANY (ARRAY['password_reset'::text, 'email_verify'::text])))
);


--
-- Name: chat_answer_cache; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.chat_answer_cache (
    question_key text NOT NULL,
    corpus_version text NOT NULL,
    status text NOT NULL,
    reply text NOT NULL,
    citations jsonb DEFAULT '[]'::jsonb NOT NULL,
    hits integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    last_used_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: chat_messages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.chat_messages (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    session_id uuid NOT NULL,
    role text NOT NULL,
    content text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT chat_messages_role_check CHECK ((role = ANY (ARRAY['user'::text, 'assistant'::text, 'system'::text])))
);


--
-- Name: chat_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.chat_sessions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    ended_at timestamp with time zone
);


--
-- Name: course_chunks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.course_chunks (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    course_id uuid NOT NULL,
    document_id uuid NOT NULL,
    chunk_index integer NOT NULL,
    page_number integer,
    content text NOT NULL,
    token_count integer,
    embedding public.vector(1024) NOT NULL,
    metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: course_documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.course_documents (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    course_id uuid NOT NULL,
    original_filename text NOT NULL,
    file_sha256 text NOT NULL,
    storage_path text NOT NULL,
    page_count integer,
    extraction_status text DEFAULT 'pending'::text NOT NULL,
    extraction_error text,
    uploaded_by uuid,
    uploaded_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: migration_007_user_backup; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.migration_007_user_backup (
    user_id uuid NOT NULL,
    is_admin boolean NOT NULL,
    captured_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: recommendations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.recommendations (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    course_id uuid NOT NULL,
    session_id uuid,
    score numeric NOT NULL,
    rationale text,
    retrieved_chunk_ids uuid[] DEFAULT '{}'::uuid[] NOT NULL,
    model_used text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: user_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_profiles (
    user_id uuid NOT NULL,
    education_level text,
    field_of_study text,
    "current_role" text,
    career_goal text,
    skills jsonb DEFAULT '[]'::jsonb NOT NULL,
    interests jsonb DEFAULT '[]'::jsonb NOT NULL,
    language_preference text DEFAULT 'th'::text,
    metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: user_requirements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_requirements (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    req_type text NOT NULL,
    req_value text NOT NULL,
    priority smallint DEFAULT 3 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT user_requirements_priority_check CHECK (((priority >= 1) AND (priority <= 5)))
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    email public.citext NOT NULL,
    password_hash text NOT NULL,
    full_name text,
    is_active boolean DEFAULT true NOT NULL,
    is_admin boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    supabase_user_id uuid,
    role text DEFAULT 'user'::text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    email_verified_at timestamp with time zone,
    failed_login_count smallint DEFAULT 0 NOT NULL,
    locked_until timestamp with time zone,
    last_login_at timestamp with time zone,
    password_scheme text DEFAULT 'bcrypt_sha256'::text NOT NULL,
    CONSTRAINT users_password_scheme_check CHECK ((password_scheme = ANY (ARRAY['bcrypt_sha256'::text, 'bcrypt'::text]))),
    CONSTRAINT users_role_check CHECK ((role = ANY (ARRAY['admin'::text, 'editor'::text, 'user'::text]))),
    CONSTRAINT users_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'approved'::text, 'rejected'::text])))
);


--
-- Name: ai_settings; Type: TABLE; Schema: web; Owner: -
--

CREATE TABLE web.ai_settings (
    id smallint DEFAULT 1 NOT NULL,
    model character varying(255) NOT NULL,
    updated_by uuid,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ai_settings_id_check CHECK ((id = 1))
);


--
-- Name: external_news; Type: TABLE; Schema: web; Owner: -
--

CREATE TABLE web.external_news (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    slug character varying(255),
    title character varying(500) NOT NULL,
    description text,
    image_url text,
    detail_url text NOT NULL,
    facebook_url text,
    source character varying(100) NOT NULL,
    published_at timestamp with time zone,
    published_text character varying(255),
    synced_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: knowledge_articles; Type: TABLE; Schema: web; Owner: -
--

CREATE TABLE web.knowledge_articles (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    title character varying(500) NOT NULL,
    content text,
    file_path text,
    file_name text,
    file_size bigint,
    created_by uuid,
    updated_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT knowledge_articles_file_size_check CHECK (((file_size IS NULL) OR (file_size >= 0)))
);


--
-- Name: news; Type: TABLE; Schema: web; Owner: -
--

CREATE TABLE web.news (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    title character varying(500) NOT NULL,
    description text,
    category character varying(100),
    published_on date,
    image_url text,
    status character varying(50) DEFAULT 'published'::character varying NOT NULL,
    created_by uuid,
    updated_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT news_status_check CHECK (((status)::text = ANY ((ARRAY['published'::character varying, 'draft'::character varying, 'archived'::character varying])::text[])))
);


--
-- Name: news_image_url_backup_20261012; Type: TABLE; Schema: web; Owner: -
--

CREATE TABLE web.news_image_url_backup_20261012 (
    id uuid,
    image_url text,
    saved_at timestamp with time zone
);


--
-- Name: site_courses; Type: TABLE; Schema: web; Owner: -
--

CREATE TABLE web.site_courses (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    course_id uuid,
    title character varying(255) NOT NULL,
    title_en character varying(255),
    description text,
    logo_url text,
    careers text[],
    detail jsonb,
    is_published boolean DEFAULT true NOT NULL,
    created_by uuid,
    updated_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: crawl_decisions crawl_decisions_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.crawl_decisions
    ADD CONSTRAINT crawl_decisions_pkey PRIMARY KEY (id);


--
-- Name: crawl_sources crawl_sources_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.crawl_sources
    ADD CONSTRAINT crawl_sources_pkey PRIMARY KEY (id);


--
-- Name: crawl_sources crawl_sources_source_url_key; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.crawl_sources
    ADD CONSTRAINT crawl_sources_source_url_key UNIQUE (source_url);


--
-- Name: credit_groups credit_groups_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.credit_groups
    ADD CONSTRAINT credit_groups_pkey PRIMARY KEY (id);


--
-- Name: curricula curricula_course_id_key; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.curricula
    ADD CONSTRAINT curricula_course_id_key UNIQUE (course_id);


--
-- Name: curricula curricula_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.curricula
    ADD CONSTRAINT curricula_pkey PRIMARY KEY (id);


--
-- Name: curricula curricula_program_id_edition_year_be_key; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.curricula
    ADD CONSTRAINT curricula_program_id_edition_year_be_key UNIQUE (program_id, edition_year_be);


--
-- Name: document_pages document_pages_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.document_pages
    ADD CONSTRAINT document_pages_pkey PRIMARY KEY (document_id, page_number);


--
-- Name: document_sections document_sections_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.document_sections
    ADD CONSTRAINT document_sections_pkey PRIMARY KEY (id);


--
-- Name: evidence evidence_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.evidence
    ADD CONSTRAINT evidence_pkey PRIMARY KEY (id);


--
-- Name: extraction_runs extraction_runs_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.extraction_runs
    ADD CONSTRAINT extraction_runs_pkey PRIMARY KEY (id);


--
-- Name: field_value_evidence field_value_evidence_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.field_value_evidence
    ADD CONSTRAINT field_value_evidence_pkey PRIMARY KEY (field_value_id, evidence_id);


--
-- Name: field_values field_values_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.field_values
    ADD CONSTRAINT field_values_pkey PRIMARY KEY (id);


--
-- Name: learning_outcomes learning_outcomes_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.learning_outcomes
    ADD CONSTRAINT learning_outcomes_pkey PRIMARY KEY (id);


--
-- Name: list_items list_items_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.list_items
    ADD CONSTRAINT list_items_pkey PRIMARY KEY (id);


--
-- Name: list_items list_items_run_id_item_type_seq_key; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.list_items
    ADD CONSTRAINT list_items_run_id_item_type_seq_key UNIQUE (run_id, item_type, seq);


--
-- Name: programs programs_name_th_degree_level_key; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.programs
    ADD CONSTRAINT programs_name_th_degree_level_key UNIQUE (name_th, degree_level);


--
-- Name: programs programs_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.programs
    ADD CONSTRAINT programs_pkey PRIMARY KEY (id);


--
-- Name: publications publications_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.publications
    ADD CONSTRAINT publications_pkey PRIMARY KEY (id);


--
-- Name: published_list_items published_list_items_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_list_items
    ADD CONSTRAINT published_list_items_pkey PRIMARY KEY (publication_id, course_id, item_type, seq);


--
-- Name: published_subject_prerequisites published_subject_prerequisites_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_subject_prerequisites
    ADD CONSTRAINT published_subject_prerequisites_pkey PRIMARY KEY (publication_id, course_id, subject_code, prerequisite_code);


--
-- Name: published_subjects published_subjects_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_subjects
    ADD CONSTRAINT published_subjects_pkey PRIMARY KEY (publication_id, course_id, code);


--
-- Name: published_values published_values_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_values
    ADD CONSTRAINT published_values_pkey PRIMARY KEY (publication_id, course_id, field_key);


--
-- Name: review_decisions review_decisions_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.review_decisions
    ADD CONSTRAINT review_decisions_pkey PRIMARY KEY (id);


--
-- Name: schema_migrations schema_migrations_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.schema_migrations
    ADD CONSTRAINT schema_migrations_pkey PRIMARY KEY (version);


--
-- Name: shadow_answers shadow_answers_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.shadow_answers
    ADD CONSTRAINT shadow_answers_pkey PRIMARY KEY (id);


--
-- Name: subjects subjects_pkey; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.subjects
    ADD CONSTRAINT subjects_pkey PRIMARY KEY (id);


--
-- Name: subjects subjects_run_id_code_key; Type: CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.subjects
    ADD CONSTRAINT subjects_run_id_code_key UNIQUE (run_id, code);


--
-- Name: auth_sessions auth_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_pkey PRIMARY KEY (id);


--
-- Name: auth_sessions auth_sessions_token_hash_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_token_hash_key UNIQUE (token_hash);


--
-- Name: auth_tokens auth_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_tokens
    ADD CONSTRAINT auth_tokens_pkey PRIMARY KEY (id);


--
-- Name: auth_tokens auth_tokens_token_hash_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_tokens
    ADD CONSTRAINT auth_tokens_token_hash_key UNIQUE (token_hash);


--
-- Name: chat_answer_cache chat_answer_cache_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chat_answer_cache
    ADD CONSTRAINT chat_answer_cache_pkey PRIMARY KEY (question_key);


--
-- Name: chat_messages chat_messages_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chat_messages
    ADD CONSTRAINT chat_messages_pkey PRIMARY KEY (id);


--
-- Name: chat_sessions chat_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chat_sessions
    ADD CONSTRAINT chat_sessions_pkey PRIMARY KEY (id);


--
-- Name: course_chunks course_chunks_document_id_chunk_index_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_chunks
    ADD CONSTRAINT course_chunks_document_id_chunk_index_key UNIQUE (document_id, chunk_index);


--
-- Name: course_chunks course_chunks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_chunks
    ADD CONSTRAINT course_chunks_pkey PRIMARY KEY (id);


--
-- Name: course_documents course_documents_course_id_file_sha256_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_documents
    ADD CONSTRAINT course_documents_course_id_file_sha256_key UNIQUE (course_id, file_sha256);


--
-- Name: course_documents course_documents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_documents
    ADD CONSTRAINT course_documents_pkey PRIMARY KEY (id);


--
-- Name: courses courses_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT courses_code_key UNIQUE (code);


--
-- Name: courses courses_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT courses_pkey PRIMARY KEY (id);


--
-- Name: migration_007_user_backup migration_007_user_backup_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.migration_007_user_backup
    ADD CONSTRAINT migration_007_user_backup_pkey PRIMARY KEY (user_id);


--
-- Name: recommendations recommendations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT recommendations_pkey PRIMARY KEY (id);


--
-- Name: user_profiles user_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_profiles
    ADD CONSTRAINT user_profiles_pkey PRIMARY KEY (user_id);


--
-- Name: user_requirements user_requirements_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_requirements
    ADD CONSTRAINT user_requirements_pkey PRIMARY KEY (id);


--
-- Name: users users_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: ai_settings ai_settings_pkey; Type: CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.ai_settings
    ADD CONSTRAINT ai_settings_pkey PRIMARY KEY (id);


--
-- Name: external_news external_news_detail_url_key; Type: CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.external_news
    ADD CONSTRAINT external_news_detail_url_key UNIQUE (detail_url);


--
-- Name: external_news external_news_pkey; Type: CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.external_news
    ADD CONSTRAINT external_news_pkey PRIMARY KEY (id);


--
-- Name: knowledge_articles knowledge_articles_pkey; Type: CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.knowledge_articles
    ADD CONSTRAINT knowledge_articles_pkey PRIMARY KEY (id);


--
-- Name: news news_pkey; Type: CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.news
    ADD CONSTRAINT news_pkey PRIMARY KEY (id);


--
-- Name: site_courses site_courses_pkey; Type: CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.site_courses
    ADD CONSTRAINT site_courses_pkey PRIMARY KEY (id);


--
-- Name: idx_crawl_decisions_source; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_crawl_decisions_source ON mko.crawl_decisions USING btree (crawl_source_id);


--
-- Name: idx_crawl_decisions_todo; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_crawl_decisions_todo ON mko.crawl_decisions USING btree (decided_at) WHERE ((superseded_at IS NULL) AND (decision = 'approve'::text) AND (ingest_finished_at IS NULL));


--
-- Name: idx_crawl_sources_checked; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_crawl_sources_checked ON mko.crawl_sources USING btree (last_checked_at DESC);


--
-- Name: idx_crawl_sources_course; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_crawl_sources_course ON mko.crawl_sources USING btree (course_code);


--
-- Name: idx_crawl_sources_needs_review; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_crawl_sources_needs_review ON mko.crawl_sources USING btree (last_checked_at DESC) WHERE needs_review;


--
-- Name: idx_crawl_sources_status; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_crawl_sources_status ON mko.crawl_sources USING btree (status);


--
-- Name: idx_document_sections_run; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_document_sections_run ON mko.document_sections USING btree (run_id, section_key);


--
-- Name: idx_extraction_runs_document; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_extraction_runs_document ON mko.extraction_runs USING btree (document_id, started_at DESC);


--
-- Name: idx_field_values_lookup; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_field_values_lookup ON mko.field_values USING btree (curriculum_id, field_key, status);


--
-- Name: idx_field_values_run; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_field_values_run ON mko.field_values USING btree (run_id);


--
-- Name: idx_list_items_lookup; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_list_items_lookup ON mko.list_items USING btree (curriculum_id, item_type, status);


--
-- Name: idx_published_subjects_lookup; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_published_subjects_lookup ON mko.published_subjects USING btree (course_id, code);


--
-- Name: idx_shadow_answers_created; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_shadow_answers_created ON mko.shadow_answers USING btree (created_at DESC);


--
-- Name: uq_crawl_decisions_active; Type: INDEX; Schema: mko; Owner: -
--

CREATE UNIQUE INDEX uq_crawl_decisions_active ON mko.crawl_decisions USING btree (crawl_source_id, file_sha256) WHERE (superseded_at IS NULL);


--
-- Name: uq_review_decisions_active; Type: INDEX; Schema: mko; Owner: -
--

CREATE UNIQUE INDEX uq_review_decisions_active ON mko.review_decisions USING btree (document_id, field_key, value_key) WHERE (superseded_at IS NULL);


--
-- Name: idx_auth_sessions_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_auth_sessions_user ON public.auth_sessions USING btree (user_id) WHERE (revoked_at IS NULL);


--
-- Name: idx_auth_tokens_lookup; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_auth_tokens_lookup ON public.auth_tokens USING btree (user_id, purpose) WHERE (used_at IS NULL);


--
-- Name: idx_chat_answer_cache_version; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_chat_answer_cache_version ON public.chat_answer_cache USING btree (corpus_version);


--
-- Name: idx_chat_messages_session; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_chat_messages_session ON public.chat_messages USING btree (session_id);


--
-- Name: idx_course_chunks_course; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_course_chunks_course ON public.course_chunks USING btree (course_id);


--
-- Name: idx_course_chunks_embedding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_course_chunks_embedding ON public.course_chunks USING ivfflat (embedding public.vector_cosine_ops) WITH (lists='100');


--
-- Name: idx_courses_tags; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_courses_tags ON public.courses USING gin (tags);


--
-- Name: idx_recommendations_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_recommendations_user ON public.recommendations USING btree (user_id);


--
-- Name: idx_user_requirements_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_requirements_type ON public.user_requirements USING btree (req_type);


--
-- Name: idx_user_requirements_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_requirements_user ON public.user_requirements USING btree (user_id);


--
-- Name: uq_users_supabase_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_users_supabase_user_id ON public.users USING btree (supabase_user_id) WHERE (supabase_user_id IS NOT NULL);


--
-- Name: idx_external_news_published; Type: INDEX; Schema: web; Owner: -
--

CREATE INDEX idx_external_news_published ON web.external_news USING btree (published_at DESC NULLS LAST);


--
-- Name: idx_news_published; Type: INDEX; Schema: web; Owner: -
--

CREATE INDEX idx_news_published ON web.news USING btree (published_on DESC NULLS LAST) WHERE ((status)::text = 'published'::text);


--
-- Name: idx_site_courses_published; Type: INDEX; Schema: web; Owner: -
--

CREATE INDEX idx_site_courses_published ON web.site_courses USING btree (is_published) WHERE is_published;


--
-- Name: uq_external_news_slug; Type: INDEX; Schema: web; Owner: -
--

CREATE UNIQUE INDEX uq_external_news_slug ON web.external_news USING btree (slug) WHERE (slug IS NOT NULL);


--
-- Name: uq_site_courses_course; Type: INDEX; Schema: web; Owner: -
--

CREATE UNIQUE INDEX uq_site_courses_course ON web.site_courses USING btree (course_id) WHERE (course_id IS NOT NULL);


--
-- Name: crawl_sources trg_crawl_sources_updated_at; Type: TRIGGER; Schema: mko; Owner: -
--

CREATE TRIGGER trg_crawl_sources_updated_at BEFORE UPDATE ON mko.crawl_sources FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


--
-- Name: evidence trg_evidence_quote; Type: TRIGGER; Schema: mko; Owner: -
--

CREATE TRIGGER trg_evidence_quote BEFORE INSERT OR UPDATE ON mko.evidence FOR EACH ROW EXECUTE FUNCTION mko.check_evidence_quote();


--
-- Name: courses trg_courses_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_courses_updated_at BEFORE UPDATE ON public.courses FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


--
-- Name: users trg_sync_user_admin_flag; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_user_admin_flag BEFORE INSERT OR UPDATE ON public.users FOR EACH ROW EXECUTE FUNCTION public.sync_user_admin_flag();


--
-- Name: user_profiles trg_user_profiles_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_user_profiles_updated_at BEFORE UPDATE ON public.user_profiles FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


--
-- Name: users trg_users_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON public.users FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


--
-- Name: ai_settings trg_ai_settings_updated_at; Type: TRIGGER; Schema: web; Owner: -
--

CREATE TRIGGER trg_ai_settings_updated_at BEFORE UPDATE ON web.ai_settings FOR EACH ROW EXECUTE FUNCTION web.touch_updated_at();


--
-- Name: knowledge_articles trg_knowledge_articles_updated_at; Type: TRIGGER; Schema: web; Owner: -
--

CREATE TRIGGER trg_knowledge_articles_updated_at BEFORE UPDATE ON web.knowledge_articles FOR EACH ROW EXECUTE FUNCTION web.touch_updated_at();


--
-- Name: news trg_news_updated_at; Type: TRIGGER; Schema: web; Owner: -
--

CREATE TRIGGER trg_news_updated_at BEFORE UPDATE ON web.news FOR EACH ROW EXECUTE FUNCTION web.touch_updated_at();


--
-- Name: site_courses trg_site_courses_updated_at; Type: TRIGGER; Schema: web; Owner: -
--

CREATE TRIGGER trg_site_courses_updated_at BEFORE UPDATE ON web.site_courses FOR EACH ROW EXECUTE FUNCTION web.touch_updated_at();


--
-- Name: crawl_decisions crawl_decisions_crawl_source_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.crawl_decisions
    ADD CONSTRAINT crawl_decisions_crawl_source_id_fkey FOREIGN KEY (crawl_source_id) REFERENCES mko.crawl_sources(id) ON DELETE CASCADE;


--
-- Name: crawl_decisions crawl_decisions_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.crawl_decisions
    ADD CONSTRAINT crawl_decisions_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE SET NULL;


--
-- Name: crawl_sources crawl_sources_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.crawl_sources
    ADD CONSTRAINT crawl_sources_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE SET NULL;


--
-- Name: credit_groups credit_groups_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.credit_groups
    ADD CONSTRAINT credit_groups_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES mko.curricula(id) ON DELETE CASCADE;


--
-- Name: credit_groups credit_groups_evidence_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.credit_groups
    ADD CONSTRAINT credit_groups_evidence_id_fkey FOREIGN KEY (evidence_id) REFERENCES mko.evidence(id);


--
-- Name: credit_groups credit_groups_parent_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.credit_groups
    ADD CONSTRAINT credit_groups_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES mko.credit_groups(id) ON DELETE CASCADE;


--
-- Name: credit_groups credit_groups_run_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.credit_groups
    ADD CONSTRAINT credit_groups_run_id_fkey FOREIGN KEY (run_id) REFERENCES mko.extraction_runs(id) ON DELETE CASCADE;


--
-- Name: curricula curricula_course_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.curricula
    ADD CONSTRAINT curricula_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: curricula curricula_primary_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.curricula
    ADD CONSTRAINT curricula_primary_document_id_fkey FOREIGN KEY (primary_document_id) REFERENCES public.course_documents(id);


--
-- Name: curricula curricula_program_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.curricula
    ADD CONSTRAINT curricula_program_id_fkey FOREIGN KEY (program_id) REFERENCES mko.programs(id);


--
-- Name: document_pages document_pages_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.document_pages
    ADD CONSTRAINT document_pages_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;


--
-- Name: document_sections document_sections_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.document_sections
    ADD CONSTRAINT document_sections_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;


--
-- Name: document_sections document_sections_run_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.document_sections
    ADD CONSTRAINT document_sections_run_id_fkey FOREIGN KEY (run_id) REFERENCES mko.extraction_runs(id) ON DELETE CASCADE;


--
-- Name: evidence evidence_document_id_page_end_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.evidence
    ADD CONSTRAINT evidence_document_id_page_end_fkey FOREIGN KEY (document_id, page_end) REFERENCES mko.document_pages(document_id, page_number) ON DELETE CASCADE;


--
-- Name: evidence evidence_document_id_page_start_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.evidence
    ADD CONSTRAINT evidence_document_id_page_start_fkey FOREIGN KEY (document_id, page_start) REFERENCES mko.document_pages(document_id, page_number) ON DELETE CASCADE;


--
-- Name: evidence evidence_run_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.evidence
    ADD CONSTRAINT evidence_run_id_fkey FOREIGN KEY (run_id) REFERENCES mko.extraction_runs(id) ON DELETE CASCADE;


--
-- Name: evidence evidence_section_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.evidence
    ADD CONSTRAINT evidence_section_id_fkey FOREIGN KEY (section_id) REFERENCES mko.document_sections(id) ON DELETE SET NULL;


--
-- Name: extraction_runs extraction_runs_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.extraction_runs
    ADD CONSTRAINT extraction_runs_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;


--
-- Name: field_value_evidence field_value_evidence_evidence_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.field_value_evidence
    ADD CONSTRAINT field_value_evidence_evidence_id_fkey FOREIGN KEY (evidence_id) REFERENCES mko.evidence(id) ON DELETE CASCADE;


--
-- Name: field_value_evidence field_value_evidence_field_value_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.field_value_evidence
    ADD CONSTRAINT field_value_evidence_field_value_id_fkey FOREIGN KEY (field_value_id) REFERENCES mko.field_values(id) ON DELETE CASCADE;


--
-- Name: field_values field_values_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.field_values
    ADD CONSTRAINT field_values_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES mko.curricula(id) ON DELETE CASCADE;


--
-- Name: field_values field_values_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.field_values
    ADD CONSTRAINT field_values_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;


--
-- Name: field_values field_values_evidence_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.field_values
    ADD CONSTRAINT field_values_evidence_id_fkey FOREIGN KEY (evidence_id) REFERENCES mko.evidence(id);


--
-- Name: field_values field_values_run_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.field_values
    ADD CONSTRAINT field_values_run_id_fkey FOREIGN KEY (run_id) REFERENCES mko.extraction_runs(id) ON DELETE CASCADE;


--
-- Name: learning_outcomes learning_outcomes_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.learning_outcomes
    ADD CONSTRAINT learning_outcomes_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES mko.curricula(id) ON DELETE CASCADE;


--
-- Name: learning_outcomes learning_outcomes_evidence_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.learning_outcomes
    ADD CONSTRAINT learning_outcomes_evidence_id_fkey FOREIGN KEY (evidence_id) REFERENCES mko.evidence(id);


--
-- Name: learning_outcomes learning_outcomes_parent_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.learning_outcomes
    ADD CONSTRAINT learning_outcomes_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES mko.learning_outcomes(id) ON DELETE CASCADE;


--
-- Name: learning_outcomes learning_outcomes_run_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.learning_outcomes
    ADD CONSTRAINT learning_outcomes_run_id_fkey FOREIGN KEY (run_id) REFERENCES mko.extraction_runs(id) ON DELETE CASCADE;


--
-- Name: list_items list_items_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.list_items
    ADD CONSTRAINT list_items_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES mko.curricula(id) ON DELETE CASCADE;


--
-- Name: list_items list_items_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.list_items
    ADD CONSTRAINT list_items_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;


--
-- Name: list_items list_items_evidence_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.list_items
    ADD CONSTRAINT list_items_evidence_id_fkey FOREIGN KEY (evidence_id) REFERENCES mko.evidence(id);


--
-- Name: list_items list_items_run_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.list_items
    ADD CONSTRAINT list_items_run_id_fkey FOREIGN KEY (run_id) REFERENCES mko.extraction_runs(id) ON DELETE CASCADE;


--
-- Name: published_list_items published_list_items_course_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_list_items
    ADD CONSTRAINT published_list_items_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: published_list_items published_list_items_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_list_items
    ADD CONSTRAINT published_list_items_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;


--
-- Name: published_list_items published_list_items_publication_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_list_items
    ADD CONSTRAINT published_list_items_publication_id_fkey FOREIGN KEY (publication_id) REFERENCES mko.publications(id) ON DELETE CASCADE;


--
-- Name: published_subject_prerequisites published_subject_prerequisites_course_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_subject_prerequisites
    ADD CONSTRAINT published_subject_prerequisites_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: published_subject_prerequisites published_subject_prerequisites_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_subject_prerequisites
    ADD CONSTRAINT published_subject_prerequisites_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE SET NULL;


--
-- Name: published_subject_prerequisites published_subject_prerequisites_publication_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_subject_prerequisites
    ADD CONSTRAINT published_subject_prerequisites_publication_id_fkey FOREIGN KEY (publication_id) REFERENCES mko.publications(id) ON DELETE CASCADE;


--
-- Name: published_subjects published_subjects_course_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_subjects
    ADD CONSTRAINT published_subjects_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: published_subjects published_subjects_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_subjects
    ADD CONSTRAINT published_subjects_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE SET NULL;


--
-- Name: published_subjects published_subjects_publication_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_subjects
    ADD CONSTRAINT published_subjects_publication_id_fkey FOREIGN KEY (publication_id) REFERENCES mko.publications(id) ON DELETE CASCADE;


--
-- Name: published_values published_values_course_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_values
    ADD CONSTRAINT published_values_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: published_values published_values_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_values
    ADD CONSTRAINT published_values_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;


--
-- Name: published_values published_values_publication_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.published_values
    ADD CONSTRAINT published_values_publication_id_fkey FOREIGN KEY (publication_id) REFERENCES mko.publications(id) ON DELETE CASCADE;


--
-- Name: review_decisions review_decisions_document_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.review_decisions
    ADD CONSTRAINT review_decisions_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;


--
-- Name: shadow_answers shadow_answers_publication_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.shadow_answers
    ADD CONSTRAINT shadow_answers_publication_id_fkey FOREIGN KEY (publication_id) REFERENCES mko.publications(id) ON DELETE SET NULL;


--
-- Name: subjects subjects_credit_group_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.subjects
    ADD CONSTRAINT subjects_credit_group_id_fkey FOREIGN KEY (credit_group_id) REFERENCES mko.credit_groups(id) ON DELETE SET NULL;


--
-- Name: subjects subjects_curriculum_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.subjects
    ADD CONSTRAINT subjects_curriculum_id_fkey FOREIGN KEY (curriculum_id) REFERENCES mko.curricula(id) ON DELETE CASCADE;


--
-- Name: subjects subjects_description_evidence_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.subjects
    ADD CONSTRAINT subjects_description_evidence_id_fkey FOREIGN KEY (description_evidence_id) REFERENCES mko.evidence(id);


--
-- Name: subjects subjects_listing_evidence_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.subjects
    ADD CONSTRAINT subjects_listing_evidence_id_fkey FOREIGN KEY (listing_evidence_id) REFERENCES mko.evidence(id);


--
-- Name: subjects subjects_run_id_fkey; Type: FK CONSTRAINT; Schema: mko; Owner: -
--

ALTER TABLE ONLY mko.subjects
    ADD CONSTRAINT subjects_run_id_fkey FOREIGN KEY (run_id) REFERENCES mko.extraction_runs(id) ON DELETE CASCADE;


--
-- Name: auth_sessions auth_sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: auth_tokens auth_tokens_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_tokens
    ADD CONSTRAINT auth_tokens_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: chat_messages chat_messages_session_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chat_messages
    ADD CONSTRAINT chat_messages_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.chat_sessions(id) ON DELETE CASCADE;


--
-- Name: chat_sessions chat_sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.chat_sessions
    ADD CONSTRAINT chat_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: course_chunks course_chunks_course_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_chunks
    ADD CONSTRAINT course_chunks_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: course_chunks course_chunks_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_chunks
    ADD CONSTRAINT course_chunks_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.course_documents(id) ON DELETE CASCADE;


--
-- Name: course_documents course_documents_course_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_documents
    ADD CONSTRAINT course_documents_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: course_documents course_documents_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_documents
    ADD CONSTRAINT course_documents_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(id);


--
-- Name: migration_007_user_backup migration_007_user_backup_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.migration_007_user_backup
    ADD CONSTRAINT migration_007_user_backup_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: recommendations recommendations_course_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT recommendations_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE CASCADE;


--
-- Name: recommendations recommendations_session_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT recommendations_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.chat_sessions(id) ON DELETE SET NULL;


--
-- Name: recommendations recommendations_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recommendations
    ADD CONSTRAINT recommendations_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: user_profiles user_profiles_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_profiles
    ADD CONSTRAINT user_profiles_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: user_requirements user_requirements_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_requirements
    ADD CONSTRAINT user_requirements_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: ai_settings ai_settings_updated_by_fkey; Type: FK CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.ai_settings
    ADD CONSTRAINT ai_settings_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: knowledge_articles knowledge_articles_created_by_fkey; Type: FK CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.knowledge_articles
    ADD CONSTRAINT knowledge_articles_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: knowledge_articles knowledge_articles_updated_by_fkey; Type: FK CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.knowledge_articles
    ADD CONSTRAINT knowledge_articles_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: news news_created_by_fkey; Type: FK CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.news
    ADD CONSTRAINT news_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: news news_updated_by_fkey; Type: FK CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.news
    ADD CONSTRAINT news_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: site_courses site_courses_course_id_fkey; Type: FK CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.site_courses
    ADD CONSTRAINT site_courses_course_id_fkey FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE SET NULL;


--
-- Name: site_courses site_courses_created_by_fkey; Type: FK CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.site_courses
    ADD CONSTRAINT site_courses_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: site_courses site_courses_updated_by_fkey; Type: FK CONSTRAINT; Schema: web; Owner: -
--

ALTER TABLE ONLY web.site_courses
    ADD CONSTRAINT site_courses_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- PostgreSQL database dump complete
--

\unrestrict PmgS4AnFHm2UnfD5L1KFjb5GobQfkqXyoYPORUMfsNJwQjM04CJHg4Eh6iSGiwJ

