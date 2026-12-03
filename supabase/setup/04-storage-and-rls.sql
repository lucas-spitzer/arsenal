-- Foundry fresh setup: storage buckets and row-level security.

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
  (
    'sources',
    'sources',
    false,
    null,
    array[
      'application/pdf',
      'text/markdown',
      'application/epub+zip',
      'application/json',
      'audio/mpeg',
      'audio/wav',
      'text/plain',
      'text/csv',
      'text/html',
      'image/png',
      'image/jpeg',
      'image/webp'
    ]
  ),
  (
    'lesson-files',
    'lesson-files',
    false,
    null,
    array[
      'application/pdf',
      'application/vnd.ms-powerpoint',
      'application/vnd.openxmlformats-officedocument.presentationml.presentation',
      'application/msword',
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      'application/vnd.ms-excel',
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      'text/plain',
      'image/png',
      'image/jpeg'
    ]
  )
on conflict (id) do nothing;

alter table public.workspaces enable row level security;
alter table public.stages enable row level security;
alter table public.workspace_stage_settings enable row level security;
alter table public.sources enable row level security;
alter table public.production_runs enable row level security;
alter table public.stage_runs enable row level security;
alter table public.ndr_segments enable row level security;
alter table public.document_chapters enable row level security;
alter table public.wiki_entries enable row level security;
alter table public.wiki_disputes enable row level security;
alter table public.wiki_ingest_batches enable row level security;
alter table public.artifacts enable row level security;
alter table public.narration_segments enable row level security;
alter table public.assessment_sets enable row level security;
alter table public.flashcards enable row level security;
alter table public.quizzes enable row level security;
alter table public.scenarios enable row level security;
alter table public.discussion_threads enable row level security;
alter table public.discussion_messages enable row level security;
alter table public.quiz_results enable row level security;
alter table public.question_progress enable row level security;
alter table public.exam_attempts enable row level security;
alter table public.exam_answers enable row level security;
alter table public.score_events enable row level security;
alter table public.competition_settings enable row level security;
alter table public.calendar_events enable row level security;
alter table public.calendar_task_completions enable row level security;
alter table public.lessons enable row level security;
alter table public.lesson_objectives enable row level security;
alter table public.lesson_resources enable row level security;
alter table public.lesson_chunks enable row level security;
alter table public.study_materials enable row level security;
alter table public.study_material_components enable row level security;
alter table public.study_material_component_versions enable row level security;
alter table public.knowledge_projects enable row level security;
alter table public.knowledge_item_plans enable row level security;

revoke all on table public.workspaces from anon, authenticated;
revoke all on table public.stages from anon, authenticated;
revoke all on table public.workspace_stage_settings from anon, authenticated;
revoke all on table public.sources from anon, authenticated;
revoke all on table public.production_runs from anon, authenticated;
revoke all on table public.stage_runs from anon, authenticated;
revoke all on table public.ndr_segments from anon, authenticated;
revoke all on table public.document_chapters from anon, authenticated;
revoke all on table public.wiki_entries from anon, authenticated;
revoke all on table public.wiki_disputes from anon, authenticated;
revoke all on table public.wiki_ingest_batches from anon, authenticated;
revoke all on table public.artifacts from anon, authenticated;
revoke all on table public.narration_segments from anon, authenticated;
revoke all on table public.assessment_sets from anon, authenticated;
revoke all on table public.flashcards from anon, authenticated;
revoke all on table public.quizzes from anon, authenticated;
revoke all on table public.scenarios from anon, authenticated;
revoke all on table public.discussion_threads from anon, authenticated;
revoke all on table public.discussion_messages from anon, authenticated;
revoke all on table public.quiz_results from anon, authenticated;
revoke all on table public.question_progress from anon, authenticated;
revoke all on table public.exam_attempts from anon, authenticated;
revoke all on table public.exam_answers from anon, authenticated;
revoke all on table public.score_events from anon, authenticated;
revoke all on table public.competition_settings from anon, authenticated;
revoke all on table public.calendar_events from anon, authenticated;
revoke all on table public.calendar_task_completions from anon, authenticated;
revoke all on table public.lessons from anon, authenticated;
revoke all on table public.lesson_objectives from anon, authenticated;
revoke all on table public.lesson_resources from anon, authenticated;
revoke all on table public.lesson_chunks from anon, authenticated;
revoke all on table public.study_materials from anon, authenticated;
revoke all on table public.study_material_components from anon, authenticated;
revoke all on table public.study_material_component_versions from anon, authenticated;
revoke all on table public.knowledge_projects from anon, authenticated;
revoke all on table public.knowledge_item_plans from anon, authenticated;

-- RAG helpers are service-role only (matches table-level revokes).
revoke execute on function public.match_ndr_segments(
  extensions.vector, uuid, double precision, integer, uuid[], text
) from public, anon, authenticated;
revoke execute on function public.match_wiki_entries(
  extensions.vector, uuid, double precision, integer, text
) from public, anon, authenticated;
revoke execute on function public.match_lesson_chunks(
  extensions.vector, uuid, double precision, integer, uuid[], text
) from public, anon, authenticated;

-- FastAPI uses the service role key for data access in V1.
