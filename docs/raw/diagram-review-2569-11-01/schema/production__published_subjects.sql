-- DDL ของ mko.published_subjects และ mko.published_subject_prerequisites
-- ดึงจาก production ด้วย pg_dump --schema-only --no-owner --no-privileges --no-comments
-- เมื่อ 1 พ.ย. 2569 · ไม่มีข้อมูลแถวและไม่มีค่าลับ
-- สองตารางนี้ไม่มี CREATE TABLE ใน repository — ดู SCHEMA_GAPS.md
--
--
-- PostgreSQL database dump
--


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

SET default_tablespace = '';

SET default_table_access_method = heap;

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
-- Name: idx_published_subjects_lookup; Type: INDEX; Schema: mko; Owner: -
--

CREATE INDEX idx_published_subjects_lookup ON mko.published_subjects USING btree (course_id, code);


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
-- PostgreSQL database dump complete
--


