-- One row in every table linked to a project, directly or through another table (Story 0322, criterion 5).
-- Run in one transaction. The test fails if a table is added to the schema and not here.
INSERT INTO projects (id, name, slug, status, created_at, updated_at)
VALUES ('35a2864c-314e-4367-eb16-84bfe126a967', 'Linked project', 'linked-project', 'ACTIVE', now(), now());
INSERT INTO sources (id, project_id, type, name, repository_url, created_at, updated_at)
VALUES ('f2ab5fb2-18da-8b84-623f-45579aa4ba11', '35a2864c-314e-4367-eb16-84bfe126a967', 'GIT_REPOSITORY', 'main', 'https://user:secret@example.test/linked.git', now(), now());
INSERT INTO analyses (id, project_id, type, status, created_at, updated_at, selected_source_id)
VALUES ('c51060e8-bc2b-5ea4-4498-bad2616e686b', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', 'x', now(), now(), 'f2ab5fb2-18da-8b84-623f-45579aa4ba11');
INSERT INTO ai_tasks (id, analysis_id, correlation_id, task_type, status, context_snapshot, created_at)
VALUES ('7b736174-35d5-d690-fa19-41af2d1db18a', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', '2e25f0d7-f24a-ffd3-5725-f2d07a493501', 'STORY_CONTEXT_ANALYSIS', 'x', '{}', now());
INSERT INTO ai_credential_bindings (id, ai_task_id, principal_id, project_id, provider, credential_handle, status, issued_at, expires_at)
VALUES ('efca45cf-7180-382e-0637-04d6d9bf8bd4', '7b736174-35d5-d690-fa19-41af2d1db18a', 'x', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', 'x', 'ACTIVE', now(), now() + interval '1 hour');
INSERT INTO ai_interaction_traces (id, ai_task_id, analysis_id, correlation_id, attempt, interaction_type, trace_level, provider, model_identifier, intent, intent_version, prompt_version, started_at, completed_at, duration_ms, validation_status, selected_knowledge_fingerprint, prompt_fingerprint, selected_fact_count, selected_observation_count, selected_insight_count, selected_engineering_event_count, grounding_fingerprint)
VALUES ('4e5d675c-bf92-dd69-ca50-b4a853e94911', '7b736174-35d5-d690-fa19-41af2d1db18a', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', 'aedf3b03-4a34-c266-4dce-368c501c393e', 1, repeat('a', 40), 'x', 'x', 'x', 'x', 'x', 'x', now(), now(), 1, repeat('a', 40), repeat('a', 64), repeat('a', 64), 1, 1, 1, 1, repeat('a', 64));
INSERT INTO ai_task_callback_rejections (id, ai_task_id, http_status, error_code, received_at)
VALUES ('c1d89947-b075-feb1-ebf0-9985aa38d7e3', '7b736174-35d5-d690-fa19-41af2d1db18a', 1, 'x', now());
INSERT INTO analysis_evolution_scopes (analysis_id, project_id, source_id, context_version, comparison_policy, base_commit, target_commit, target_committed_at, merge_commit)
VALUES ('c51060e8-bc2b-5ea4-4498-bad2616e686b', '35a2864c-314e-4367-eb16-84bfe126a967', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11', 'x', 'x', repeat('b', 40), repeat('a', 40), now(), false);
INSERT INTO analysis_execution_diagnostics (analysis_id, source_count, fact_count, observation_count, warning_count, error_count, collector_count, successful_collectors, collectors_with_warnings, failed_collectors, collection_complete, truncated, resolved_revisions, collector_versions, collected_at)
VALUES ('c51060e8-bc2b-5ea4-4498-bad2616e686b', 1, 1, 1, 1, 1, 1, 1, 1, 1, false, false, '{}', '{}', now());
INSERT INTO artifacts (id, project_id, name, type, created_at, updated_at)
VALUES ('e4e2753c-728e-f591-7b21-4a9fdd7cc837', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', 'x', now(), now());
INSERT INTO challenges (id, project_id, title, created_at, updated_at)
VALUES ('6b393b6b-209b-981e-9c55-2d3d3814c420', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', now(), now());
INSERT INTO collection_warnings (id, analysis_id, source_id, collector_type, collector_version, code, severity, message, metadata, occurred_at)
VALUES ('ff46edba-47a2-cb05-debb-32c6731d5acd', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11', 'x', 'x', 'x', 'x', 'x', '{}', now());
INSERT INTO project_commits (id, project_id, source_id, commit_hash, committed_at, subject, full_message, root_commit, merge_commit, files_changed, insertions, deletions, binary_files, imported_at)
VALUES ('0c064ca9-3d1c-0714-1304-1ca30c824f8c', '35a2864c-314e-4367-eb16-84bfe126a967', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11', repeat('a', 64), now(), 'x', 'x', false, false, 1, 1, 1, 1, now());
INSERT INTO commit_changed_files (id, project_commit_id, change_type, binary_file, insertions, deletions)
VALUES ('e615938a-51e8-12b8-9622-ea6bcb73d529', '0c064ca9-3d1c-0714-1304-1ca30c824f8c', 'x', false, 1, 1);
INSERT INTO commit_parents (id, project_commit_id, parent_index, parent_hash)
VALUES ('b67529ba-717a-ac00-84b3-0d1467f14245', '0c064ca9-3d1c-0714-1304-1ca30c824f8c', 1, repeat('a', 64));
INSERT INTO validatable_proposals (id, project_id, analysis_id, type, status, payload, created_at, ai_task_id)
VALUES ('6285aafd-1ad6-f7ae-2a74-fe5e96484174', '35a2864c-314e-4367-eb16-84bfe126a967', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', 'x', 'x', '{}', now(), '7b736174-35d5-d690-fa19-41af2d1db18a');
INSERT INTO decisions (id, project_id, title, context, choice, rationale, created_at, updated_at, proposal_id)
VALUES ('ef22c14d-ceba-f7e2-d91b-b723fdf5bbc9', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', 'x', 'x', 'x', now(), now(), '6285aafd-1ad6-f7ae-2a74-fe5e96484174');
INSERT INTO documentations (id, project_id, title, type, content, version, created_at, updated_at)
VALUES ('5269bc8f-c364-8305-f647-23d979909a1b', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', 'x', 'x', 1, now(), now());
INSERT INTO validations (id, proposal_id, decision, validated_at, channel, decided_by, decided_by_kind)
VALUES ('a81aaa07-81c2-6505-6d03-a0138cf839b3', '6285aafd-1ad6-f7ae-2a74-fe5e96484174', 'x', now(), 'WEB', 'owner', 'HUMAN');
INSERT INTO engineering_events (id, project_id, analysis_id, proposal_id, validation_id, source_id, category, title, summary, significance, base_commit, target_commit, occurred_at, created_at)
VALUES ('90ce0c52-12fb-ece9-5911-3fbb7c205486', '35a2864c-314e-4367-eb16-84bfe126a967', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', '6285aafd-1ad6-f7ae-2a74-fe5e96484174', 'a81aaa07-81c2-6505-6d03-a0138cf839b3', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11', 'x', 'x', 'x', 'x', repeat('b', 40), repeat('a', 40), now(), now());
INSERT INTO engineering_stories (id, project_id, story_number, title, created_at, updated_at)
VALUES ('f0363d1a-8a29-60a8-d8d0-175ae213c56f', '35a2864c-314e-4367-eb16-84bfe126a967', 1, 'x', now(), now());
INSERT INTO facts (id, analysis_id, type, content, source, detected_at)
VALUES ('f1333231-5512-1390-aee8-9d77c925091c', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', 'x', 'x', 'x', now());
INSERT INTO fact_evidence_references (fact_id, reference)
VALUES ('f1333231-5512-1390-aee8-9d77c925091c', 'x');
INSERT INTO generated_deliverables (id, project_id, analysis_id, type, audience, style, language, title, content, prompt_version, prompt_digest, provider, model_identifier, generated_at)
VALUES ('1572b320-4e07-2ec0-3648-f2db88f513be', '35a2864c-314e-4367-eb16-84bfe126a967', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', 'x', 'x', 'x', 'x', 'x', 'x', 'x', repeat('a', 64), 'x', 'x', now());
INSERT INTO insights (id, project_id, analysis_id, type, severity, title, content, created_at, proposal_id, validation_id, updated_at)
VALUES ('d985c035-94f5-f476-782b-0eb66d7458cd', '35a2864c-314e-4367-eb16-84bfe126a967', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', 'x', 'x', 'x', 'x', now(), '6285aafd-1ad6-f7ae-2a74-fe5e96484174', 'a81aaa07-81c2-6505-6d03-a0138cf839b3', now());
INSERT INTO generated_deliverable_insights (deliverable_id, insight_id)
VALUES ('1572b320-4e07-2ec0-3648-f2db88f513be', 'd985c035-94f5-f476-782b-0eb66d7458cd');
INSERT INTO knowledge_events (id, project_id, title, type, created_at, updated_at)
VALUES ('bfb551dc-d6d1-dbae-d151-790ccf814f5a', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', 'x', now(), now());
INSERT INTO knowledge_relations (id, project_id, source_entity_type, source_entity_id, target_entity_type, target_entity_id, relation_type, created_at)
VALUES ('55b57edb-4991-0dc4-4623-3aec2cfe928d', '35a2864c-314e-4367-eb16-84bfe126a967', 'CHALLENGE', '09fda6d7-6392-8af8-5665-62eaa7f0f1e6', 'DECISION', '91db5ae6-b1bd-1030-3547-993e256d8a63', 'RESOLVES', now());
INSERT INTO live_evaluation_preparations (id, project_id, principal_id, idempotency_key_hash, idempotency_scope_hash, request_digest, plan_digest, status, plan_snapshot, created_at, expires_at)
VALUES ('ddbd051a-aa34-088d-cc35-651cb1f0d4b3', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', repeat('a', 64), repeat('a', 64), repeat('a', 64), repeat('a', 64), 'x', '{}', now(), now() + interval '1 hour');
INSERT INTO live_evaluation_authorizations (id, preparation_id, requester_id, idempotency_key_hash, plan_digest, status, created_at, expires_at)
VALUES ('34117b2b-5b22-f604-90b5-a98a52a03d7e', 'ddbd051a-aa34-088d-cc35-651cb1f0d4b3', 'x', repeat('a', 64), repeat('a', 64), 'x', now(), now() + interval '1 hour');
INSERT INTO maintenance_findings (id, project_id, context_surface, issue_type, severity, status, suggested_action, human_review_required, summary)
VALUES ('adb28258-b6f6-0b94-fe5d-d86cd448e67a', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', 'x', 'x', 'x', 'x', false, 'x');
INSERT INTO maintenance_assessments (id, finding_id, project_id, confidence_level, semantic_classification, recommended_action, rationale)
VALUES ('60f40f7d-b69c-6dbe-f251-80d6bd3c00e5', 'adb28258-b6f6-0b94-fe5d-d86cd448e67a', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', repeat('a', 40), 'x', 'x');
INSERT INTO maintenance_finding_actions (id, finding_id, action_type, acted_by)
VALUES ('2a927270-6a52-d9b0-8059-d3471b54f7e2', 'adb28258-b6f6-0b94-fe5d-d86cd448e67a', 'x', '8e00494e-2825-d056-b707-d41efc5f02e3');
INSERT INTO mcp_delegation_grants (id, token_hash, technical_actor_id, human_principal_id, audience, project_id, scopes, status, issued_at, expires_at)
VALUES ('719e528e-10a4-10ec-5707-aed774e0e8db', repeat('a', 64), 'x', 'x', 'x', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', 'ACTIVE', now(), now() + interval '1 hour');
INSERT INTO mcp_session_lifecycle_events (id, project_id, agent_session_id, event_type, occurred_at, received_at)
VALUES ('752abfeb-d724-923b-cc42-e259f17b5c20', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', repeat('a', 64), now(), now());
INSERT INTO mcp_tool_events (id, project_id, instance_id, operation_id, event_type, status, generation, schema_version, occurred_at, received_at)
VALUES ('23efa663-3af0-bbc7-e926-6d90afbb6ddf', '35a2864c-314e-4367-eb16-84bfe126a967', repeat('a', 64), repeat('a', 64), 'x', 'x', 1, repeat('a', 64), now(), now());
INSERT INTO milestones (id, project_id, name, status, started_at, created_at, updated_at)
VALUES ('9b680059-d7f7-ea92-ea57-8a9ceeb0f0db', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', 'x', now(), now(), now());
INSERT INTO observations (id, analysis_id, type, content, created_at, rule_id, rule_version)
VALUES ('b4120c94-0fff-ff69-5d92-5df1eaefd399', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', 'x', 'x', now(), 'x', 'x');
INSERT INTO observation_facts (observation_id, fact_id)
VALUES ('b4120c94-0fff-ff69-5d92-5df1eaefd399', 'f1333231-5512-1390-aee8-9d77c925091c');
INSERT INTO project_human_context_inputs (id, project_id, title, content_markdown, input_type, status)
VALUES ('cb7ba013-3014-84ba-dbbd-e4dca89df2fe', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', 'x', 'x', 'x');
INSERT INTO project_memberships (id, principal_id, project_id, role)
VALUES ('6fcc036d-6038-56e6-61c6-88b1a8cdd45b', 'x', '35a2864c-314e-4367-eb16-84bfe126a967', 'PROJECT_READER');
INSERT INTO project_profile_snapshots (id, project_id, analysis_id, profile_version, renderer_version, generated_at, resolved_revisions, completeness_status, collection_complete, truncated, warning_count, error_count, successful_collector_count, collectors_with_warnings_count, failed_collector_count, sections, deterministic_summary, source_observations, characteristic_count)
VALUES ('61829c47-0b3e-f11f-9301-1cdce63f2f0a', '35a2864c-314e-4367-eb16-84bfe126a967', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', 'x', 'x', now(), '{}', 'x', false, false, 1, 1, 1, 1, 1, '{}', 'x', '{}', 1);
INSERT INTO project_source_freshness (id, project_id, source_id, baseline_analysis_id, status, guidance, requested_revision, current_revision, checked_at)
VALUES ('a610cf1a-f48f-21ce-bf25-40f897e113f9', '35a2864c-314e-4367-eb16-84bfe126a967', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11', 'c51060e8-bc2b-5ea4-4498-bad2616e686b', 'x', 'x', 'x', repeat('a', 64), now());
INSERT INTO query_understanding_executions (id, project_id, story_id, source_id, resolved_revision, revision_source, original_question, question_digest, request_digest, correlation_id, status, deadline_at, created_at)
VALUES ('3337d11b-ce52-92ca-51b6-e823b79fe5d2', '35a2864c-314e-4367-eb16-84bfe126a967', 'f0363d1a-8a29-60a8-d8d0-175ae213c56f', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11', 'x', 'x', 'x', repeat('a', 64), repeat('a', 64), 'f3e7e96f-2ae9-7c4d-73d0-7e52abc01328', 'RESERVED', now() + interval '1 hour', now());
INSERT INTO repository_observation_failures (source_id, failure_code, attempts, failing_since, last_failed_at)
VALUES ('f2ab5fb2-18da-8b84-623f-45579aa4ba11', repeat('a', 40), 1, now(), now());
INSERT INTO repository_sync_jobs (id, project_id, source_id, to_revision, reason, status, created_at)
VALUES ('bd122a23-7b48-d4b1-58cf-872cb416cb1f', '35a2864c-314e-4367-eb16-84bfe126a967', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11', repeat('a', 64), 'x', 'x', now());
INSERT INTO retrieval_adr_index_coverage (project_id, source_repository_id, generation_id, target_revision, embedding_model, status)
VALUES ('35a2864c-314e-4367-eb16-84bfe126a967', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11', '7b033ac7-88c2-aef2-0cdc-221f3c6ab37d', repeat('a', 64), 'x', 'PENDING');
INSERT INTO retrieval_corpus_generations (generation_id, project_id, source_repository_id, corpus, role, status, target_revision, embedding_model)
VALUES ('59a07726-39ce-9da1-9716-0b6bfe1c8f87', '35a2864c-314e-4367-eb16-84bfe126a967', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11', 'ADR', 'ACTIVE', 'COMPLETE', repeat('a', 64), 'x');
INSERT INTO retrieval_documents (id, project_id, source_type, source_id, trust_tier, title, content, content_hash, source_repository_id)
VALUES ('ed94ce34-9155-291d-8916-6a00accde194', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', '1e4f4ac6-5f1a-e270-6f49-33e2910259ae', 'x', 'x', 'x', repeat('a', 64), 'f2ab5fb2-18da-8b84-623f-45579aa4ba11');
INSERT INTO retrieval_document_chunks (id, document_id, project_id, source_repository_id, source_id, generation_id, chunker_version, ordinal, start_byte, end_byte, chunk_hash, vector_space_id, embedding, corpus)
VALUES ('c3146f29-40c2-e4b8-ea72-13f65993d0a1', 'ed94ce34-9155-291d-8916-6a00accde194', '35a2864c-314e-4367-eb16-84bfe126a967', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11', 'a7e06c3a-785d-e37c-059e-e92d8d6fd3d9', 'f4b8aed7-7af9-4b62-2d55-3a7023ac787c', 'x', 1, 1, 2, repeat('a', 64), 'x', ('[' || rtrim(repeat('0,', 1536), ',') || ']')::vector, 'ADR');
INSERT INTO retrieval_indexing_queue (id, project_id, source_type, source_id, source_repository_id)
VALUES ('f5b96d09-8bf4-30ee-5fd8-02547a5bf203', '35a2864c-314e-4367-eb16-84bfe126a967', 'x', '9cad72d2-1cff-6b0b-60a1-f93e49652439', 'f2ab5fb2-18da-8b84-623f-45579aa4ba11');
INSERT INTO story_context_analyses (id, story_id, ai_task_id, analysis_snapshot, context_digest, created_at)
VALUES ('e1a54f21-fb9d-1e18-0799-a538725c3e1b', 'f0363d1a-8a29-60a8-d8d0-175ae213c56f', '7b736174-35d5-d690-fa19-41af2d1db18a', '{}', repeat('a', 64), now());
INSERT INTO story_context_operations (operation_id, status, ai_task_id, created_at, updated_at, query_understanding_execution_id)
VALUES ('c136ebc9-7a0b-2ddc-a6d9-c3968d480dac', 'RESERVED', '7b736174-35d5-d690-fa19-41af2d1db18a', now(), now(), '3337d11b-ce52-92ca-51b6-e823b79fe5d2');
-- Links between two rows of one kind, and the two references that point to each other.
CREATE TEMP TABLE copied_task ON COMMIT DROP AS SELECT * FROM ai_tasks;
UPDATE copied_task SET parent_snapshot_id = id;
UPDATE copied_task SET id = '00000000-0000-4000-8000-0000000000a1', correlation_id = '00000000-0000-4000-8000-0000000000a2';
INSERT INTO ai_tasks SELECT * FROM copied_task;
CREATE TEMP TABLE copied_operation ON COMMIT DROP AS SELECT * FROM story_context_operations;
UPDATE copied_operation SET confirmed_ambiguous_operation_id = operation_id;
UPDATE copied_operation SET operation_id = '00000000-0000-4000-8000-0000000000b1', ai_task_id = NULL, query_understanding_execution_id = NULL;
INSERT INTO story_context_operations SELECT * FROM copied_operation;
UPDATE query_understanding_executions SET story_context_operation_id = (SELECT operation_id FROM story_context_operations WHERE ai_task_id IS NOT NULL);
INSERT INTO project_agent_access (project_id) VALUES ('35a2864c-314e-4367-eb16-84bfe126a967');
