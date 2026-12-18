-- Foundry fresh setup: all application tables (final schema).

-- ---------------------------------------------------------------------------
-- Workspaces
-- ---------------------------------------------------------------------------

create table public.workspaces (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users (id) on delete cascade,
  name text not null,
  slug text not null,
  description text,
  status text not null default 'active',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint workspaces_status_check
    check (status in ('active', 'archived')),
  constraint workspaces_slug_key unique (slug)
);

create index workspaces_owner_id_idx on public.workspaces (owner_id);
create unique index workspaces_name_lower_key on public.workspaces (lower(name));

create trigger workspaces_set_updated_at
before update on public.workspaces
for each row
execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Stages (versioned pipeline step definitions)
-- ---------------------------------------------------------------------------

create table public.stages (
  id uuid primary key default gen_random_uuid(),
  stage_id text not null,
  version text not null,
  module text not null,
  name text not null,
  description text,
  modalities text[] not null default '{}',
  input_schema jsonb not null default '{}',
  output_schema jsonb not null default '{}',
  prompts jsonb not null default '{}',
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  constraint stages_module_check
    check (module in ('intellex', 'mathesys', 'qngen')),
  constraint stages_stage_id_version_key
    unique (stage_id, version)
);

create index stages_module_active_idx
on public.stages (module)
where is_active = true;

-- ---------------------------------------------------------------------------
-- Per-workspace LLM overrides for pipeline stage actions
-- ---------------------------------------------------------------------------

create table public.workspace_stage_settings (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  stage_action text not null,
  provider text not null,
  model text not null,
  reasoning_effort text,
  reasoning_tokens integer,
  voice_id text,
  image_quality text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint workspace_stage_settings_provider_check
    check (provider in ('openai', 'anthropic', 'google', 'speechify', 'elevenlabs', 'cartesia', 'xai')),
  constraint workspace_stage_settings_reasoning_tokens_check
    check (reasoning_tokens is null or reasoning_tokens > 0),
  constraint workspace_stage_settings_workspace_action_key
    unique (workspace_id, stage_action)
);

create index workspace_stage_settings_workspace_id_idx
on public.workspace_stage_settings (workspace_id);

create trigger workspace_stage_settings_set_updated_at
before update on public.workspace_stage_settings
for each row
execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Sources (uploaded files)
-- ---------------------------------------------------------------------------

create table public.sources (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  owner_id uuid not null references auth.users (id) on delete cascade,
  filename text not null,
  slug text not null,
  mime_type text not null,
  storage_path text not null,
  file_hash text not null,
  file_size_bytes bigint not null,
  source_metadata jsonb not null default '{}',
  status text not null default 'stored',
  -- 'document' runs the ingest pipeline; 'structured_data' is stored as-is.
  source_kind text not null default 'document',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint sources_status_check
    check (status in ('stored', 'processing', 'ready', 'failed', 'awaiting_file')),
  constraint sources_source_kind_check
    check (source_kind in ('document', 'structured_data')),
  constraint sources_phase_check
    check (phase in ('I', 'II')),
  constraint sources_workspace_file_hash_key
    unique (workspace_id, file_hash),
  constraint sources_workspace_slug_key
    unique (workspace_id, slug)
);

create index sources_workspace_id_idx on public.sources (workspace_id);
create index sources_owner_id_idx on public.sources (owner_id);

create trigger sources_set_updated_at
before update on public.sources
for each row
execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Production runs (pipeline orchestration)
-- ---------------------------------------------------------------------------

create table public.production_runs (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  owner_id uuid not null references auth.users (id) on delete cascade,
  -- Display name for runs without sources (Study Material uses its title).
  label text,
  source_ids uuid[] not null default '{}',
  target_artifacts text[] not null default '{}',
  pipeline jsonb not null default '[]',
  status text not null default 'queued',
  error text,
  cost_usd numeric(12, 6) not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  completed_at timestamptz,
  constraint production_runs_status_check
    check (status in ('queued', 'running', 'completed', 'failed', 'cancelled')),
  constraint production_runs_phase_check
    check (phase in ('I', 'II'))
);

create index production_runs_workspace_id_idx on public.production_runs (workspace_id);
create index production_runs_status_idx on public.production_runs (status);
create index production_runs_cost_usd_idx on public.production_runs (cost_usd);

create trigger production_runs_set_updated_at
before update on public.production_runs
for each row
execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Stage runs (execution + immutable output)
-- ---------------------------------------------------------------------------

create table public.stage_runs (
  id uuid primary key default gen_random_uuid(),
  production_run_id uuid references public.production_runs (id) on delete set null,
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  stage_id text not null,
  stage_version text not null,
  module text not null,
  status text not null default 'queued',
  inputs jsonb not null default '{}',
  output jsonb,
  promoted jsonb not null default '{}',
  model text,
  token_usage jsonb not null default '{}',
  api_usage jsonb not null default '{}',
  cost_usd numeric(12, 6) not null default 0,
  error text,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  completed_at timestamptz,
  constraint stage_runs_module_check
    check (module in ('intellex', 'mathesys', 'qngen')),
  constraint stage_runs_status_check
    check (status in ('queued', 'running', 'completed', 'failed', 'cancelled')),
  constraint stage_runs_stage_fk
    foreign key (stage_id, stage_version)
    references public.stages (stage_id, version)
);

create index stage_runs_production_run_id_idx on public.stage_runs (production_run_id);
create index stage_runs_workspace_id_idx on public.stage_runs (workspace_id);
create index stage_runs_status_idx on public.stage_runs (status);
create index stage_runs_cost_usd_idx on public.stage_runs (cost_usd);

-- ---------------------------------------------------------------------------
-- NDR segments (parsed and chunked source content)
-- text = plain (LLM / embeddings / narration); md = inline markdown for Reader
-- ---------------------------------------------------------------------------

create table public.ndr_segments (
  id uuid primary key default gen_random_uuid(),
  source_id uuid not null references public.sources (id) on delete cascade,
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  sequence_index integer not null,
  kind text not null,
  text text not null,
  md text,
  locator jsonb not null default '{}',
  embedding extensions.vector(1536),
  embedded_at timestamptz,
  created_at timestamptz not null default now(),
  constraint ndr_segments_kind_check
    check (kind in ('heading', 'paragraph', 'list_item', 'table', 'caption', 'figure')),
  constraint ndr_segments_source_sequence_key
    unique (source_id, sequence_index)
);

create index ndr_segments_source_id_idx on public.ndr_segments (source_id);
create index ndr_segments_workspace_id_idx on public.ndr_segments (workspace_id);
create index ndr_segments_source_sequence_idx
on public.ndr_segments (source_id, sequence_index);
create index ndr_segments_embedding_idx
on public.ndr_segments using hnsw (embedding extensions.vector_cosine_ops);

-- ---------------------------------------------------------------------------
-- Document chapters (persisted chapter/section segmentation)
-- ---------------------------------------------------------------------------

create table public.document_chapters (
  id uuid primary key default gen_random_uuid(),
  source_id uuid not null references public.sources (id) on delete cascade,
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  sequence_index integer not null,
  title text not null,
  level integer not null default 1,
  segment_ids uuid[] not null,
  sections jsonb not null default '[]',
  created_at timestamptz not null default now(),
  constraint document_chapters_source_sequence_key
    unique (source_id, sequence_index)
);

create index document_chapters_source_id_idx on public.document_chapters (source_id);
create index document_chapters_workspace_id_idx on public.document_chapters (workspace_id);

-- ---------------------------------------------------------------------------
-- Wiki entries and dispute logging
-- ---------------------------------------------------------------------------

create table public.wiki_entries (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  preferred_label text not null,
  canonical_slug text not null,
  definition text not null,
  significance text,
  category text,
  items jsonb not null default '[]',
  pronunciation text,
  aliases text[] not null default '{}',
  prerequisites uuid[] not null default '{}',
  importance text not null default 'supporting',
  status text not null default 'canonical',
  entry_kind text not null default 'term',
  evidence jsonb not null default '[]',
  origin jsonb not null default '{}',
  confidence double precision,
  selection_score double precision,
  embedding extensions.vector(1536),
  embedded_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint wiki_entries_importance_check
    check (importance in ('essential', 'supporting', 'contextual')),
  constraint wiki_entries_status_check
    check (status in ('candidate', 'canonical', 'disputed', 'deprecated', 'rejected')),
  constraint wiki_entries_entry_kind_check
    check (entry_kind in ('term', 'list', 'elo', 'abbreviation', 'compare')),
  constraint wiki_entries_items_check
    check (jsonb_typeof(items) = 'array'),
  constraint wiki_entries_workspace_slug_key
    unique (workspace_id, canonical_slug),
  constraint wiki_entries_phase_check
    check (phase in ('I', 'II'))
);

create index wiki_entries_workspace_id_idx on public.wiki_entries (workspace_id);
create index wiki_entries_status_idx on public.wiki_entries (workspace_id, status);
create index wiki_entries_workspace_status_score_idx
on public.wiki_entries (workspace_id, status, selection_score);
create index wiki_entries_embedding_idx
on public.wiki_entries using hnsw (embedding extensions.vector_cosine_ops);

create trigger wiki_entries_set_updated_at
before update on public.wiki_entries
for each row
execute function public.set_updated_at();

create table public.wiki_disputes (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  wiki_entry_id uuid references public.wiki_entries (id) on delete set null,
  term_label text not null,
  existing_definition text,
  proposed_definition text not null,
  stage_run_id uuid references public.stage_runs (id) on delete set null,
  source_id uuid references public.sources (id) on delete set null,
  status text not null default 'open',
  created_at timestamptz not null default now(),
  constraint wiki_disputes_status_check
    check (status in ('open', 'resolved'))
);

create index wiki_disputes_workspace_id_idx on public.wiki_disputes (workspace_id);
create index wiki_disputes_wiki_entry_id_idx on public.wiki_disputes (wiki_entry_id);

-- ---------------------------------------------------------------------------
-- Wiki ingest batches (manual authoring drafts; never provisional wiki rows)
-- ---------------------------------------------------------------------------

create table public.wiki_ingest_batches (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  source_id uuid references public.sources (id) on delete set null,
  production_run_id uuid references public.production_runs (id) on delete set null,
  title text not null,
  -- Empty while status = transcribing (file ingest); filled after transcription
  -- or immediately for paste-notes batches.
  raw_notes text not null default '',
  chapter_hint text,
  chapter jsonb,
  status text not null default 'draft',
  entries jsonb not null default '[]',
  unparsed_fragments jsonb not null default '[]',
  -- Uploaded note files: [{order, filename, mime_type, storage_path, byte_size}]
  attachments jsonb not null default '[]',
  transcription_error text,
  model text,
  cost_usd numeric(12, 6),
  committed_entry_ids uuid[] not null default '{}',
  committed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint wiki_ingest_batches_status_check
    check (
      status in (
        'transcribing',
        'transcribed',
        'structuring',
        'draft',
        'committed',
        'discarded',
        'failed'
      )
    ),
  constraint wiki_ingest_batches_phase_check
    check (phase in ('I', 'II'))
);

create index wiki_ingest_batches_workspace_id_idx
on public.wiki_ingest_batches (workspace_id);
create index wiki_ingest_batches_source_id_idx
on public.wiki_ingest_batches (source_id);
create index wiki_ingest_batches_production_run_id_idx
on public.wiki_ingest_batches (production_run_id);
create index wiki_ingest_batches_status_idx
on public.wiki_ingest_batches (workspace_id, status);

create trigger wiki_ingest_batches_set_updated_at
before update on public.wiki_ingest_batches
for each row
execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Generated artifacts
-- ---------------------------------------------------------------------------

create table public.artifacts (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  source_id uuid references public.sources (id) on delete set null,
  production_run_id uuid references public.production_runs (id) on delete set null,
  artifact_type text not null,
  format text not null,
  filename text not null,
  storage_path text not null,
  file_size_bytes bigint not null default 0,
  manifest jsonb not null default '{}',
  origin jsonb not null default '{}',
  created_at timestamptz not null default now(),
  constraint artifacts_type_check
    check (
      artifact_type in (
        'electronic_book',
        'narration_audio',
        'wiki_json',
        'study_material',
        'audiobook'
      )
    ),
  constraint artifacts_phase_check
    check (phase in ('I', 'II'))
);

create index artifacts_workspace_id_idx on public.artifacts (workspace_id);
create index artifacts_source_id_idx on public.artifacts (source_id);
create index artifacts_production_run_id_idx on public.artifacts (production_run_id);

-- ---------------------------------------------------------------------------
-- Study Material (Foundry Design tab): template + theme + generated components
-- ---------------------------------------------------------------------------

create table public.study_materials (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  owner_id uuid not null references auth.users (id) on delete cascade,
  title text not null,
  slug text not null,
  theme_id text not null,
  template_id text not null,
  -- {logo_locked, logo_id, footer_text, section_notes}
  options jsonb not null default '{}',
  status text not null default 'configuring',
  -- Orchestrator plan per template section, after the fit loop.
  layout jsonb not null default '{}',
  validation jsonb not null default '{}',
  production_run_id uuid references public.production_runs (id) on delete set null,
  artifact_id uuid references public.artifacts (id) on delete set null,
  final_html_path text,
  error text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  finalized_at timestamptz,
  constraint study_materials_status_check
    check (status in ('configuring', 'generating', 'draft', 'finalizing', 'finalized', 'failed')),
  constraint study_materials_workspace_slug_key
    unique (workspace_id, slug),
  constraint study_materials_phase_check
    check (phase in ('I', 'II'))
);

create index study_materials_workspace_id_idx on public.study_materials (workspace_id);
create index study_materials_production_run_id_idx on public.study_materials (production_run_id);

create trigger study_materials_set_updated_at
before update on public.study_materials
for each row
execute function public.set_updated_at();

create table public.study_material_components (
  id uuid primary key default gen_random_uuid(),
  study_material_id uuid not null references public.study_materials (id) on delete cascade,
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  section_id text not null,
  component_type text not null,
  position integer not null default 0,
  instructions text not null default '',
  settings jsonb not null default '{}',
  -- Uploaded inputs: [{id, filename, mime_type, storage_path, file_size_bytes}]
  files jsonb not null default '[]',
  active_version_id uuid,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint study_material_components_type_check
    check (component_type in ('text', 'diagram', 'image'))
);

create index study_material_components_material_idx
on public.study_material_components (study_material_id);

create trigger study_material_components_set_updated_at
before update on public.study_material_components
for each row
execute function public.set_updated_at();

create table public.study_material_component_versions (
  id uuid primary key default gen_random_uuid(),
  component_id uuid not null references public.study_material_components (id) on delete cascade,
  study_material_id uuid not null references public.study_materials (id) on delete cascade,
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  version integer not null,
  -- text: {html, summary, word_count}; diagram: {svg, spec, aspect, caption}; image: {mime_type, width, height, alt, prompt}
  output jsonb not null default '{}',
  output_path text,
  instructions text not null default '',
  model text,
  provider text,
  settings jsonb not null default '{}',
  theme_id text not null,
  file_refs jsonb not null default '[]',
  stage_run_id uuid references public.stage_runs (id) on delete set null,
  created_at timestamptz not null default now(),
  constraint study_material_component_versions_key
    unique (component_id, version)
);

create index study_material_component_versions_material_idx
on public.study_material_component_versions (study_material_id);

alter table public.study_material_components
add constraint study_material_components_active_version_fk
foreign key (active_version_id)
references public.study_material_component_versions (id)
on delete set null;

-- ---------------------------------------------------------------------------
-- Narration segments (per-paragraph audio + word timings for the Reader)
-- ---------------------------------------------------------------------------

create table public.narration_segments (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  source_id uuid not null references public.sources (id) on delete cascade,
  chapter_id uuid references public.document_chapters (id) on delete set null,
  segment_id uuid not null references public.ndr_segments (id) on delete cascade,
  provider text not null,
  voice_id text not null,
  model_id text not null,
  text_hash text not null,
  audio_path text not null,
  duration_seconds double precision not null default 0,
  words jsonb not null default '[]',
  alignment_source text not null default 'provider'
    check (alignment_source in ('provider', 'forced', 'estimated')),
  alignment_quality jsonb not null default '{}',
  request_id text,
  character_count integer not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint narration_segments_variant_key
    unique (segment_id, model_id, voice_id)
);

create index narration_segments_source_id_idx
on public.narration_segments (source_id);
create index narration_segments_workspace_id_idx
on public.narration_segments (workspace_id);
create index narration_segments_active_variant_idx
on public.narration_segments (source_id, updated_at desc, model_id, voice_id);

create trigger narration_segments_set_updated_at
before update on public.narration_segments
for each row
execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Assessment sets and promoted QnGen entities
-- ---------------------------------------------------------------------------

create table public.assessment_sets (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  source_id uuid references public.sources (id) on delete set null,
  production_run_id uuid references public.production_runs (id) on delete set null,
  stage_run_id uuid references public.stage_runs (id) on delete set null,
  title text not null,
  learning_goal text,
  assessment_types text[] not null default '{}',
  items jsonb not null default '[]',
  origin jsonb not null default '{}',
  created_at timestamptz not null default now(),
  constraint assessment_sets_phase_check
    check (phase in ('I', 'II'))
);

create index assessment_sets_workspace_id_idx on public.assessment_sets (workspace_id);
create index assessment_sets_source_id_idx on public.assessment_sets (source_id);
create index assessment_sets_production_run_id_idx on public.assessment_sets (production_run_id);

create table public.flashcards (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  source_id uuid references public.sources (id) on delete set null,
  production_run_id uuid references public.production_runs (id) on delete set null,
  stage_run_id uuid references public.stage_runs (id) on delete set null,
  assessment_set_id uuid references public.assessment_sets (id) on delete set null,
  item_id uuid,
  subtype text not null default 'basic',
  front text not null,
  back text not null,
  difficulty text not null default 'medium',
  tags text[] not null default '{}',
  citations jsonb not null default '[]',
  origin jsonb not null default '{}',
  created_at timestamptz not null default now(),
  constraint flashcards_difficulty_check
    check (difficulty in ('easy', 'medium', 'hard')),
  constraint flashcards_phase_check
    check (phase in ('I', 'II'))
);

create index flashcards_workspace_id_idx on public.flashcards (workspace_id);
create index flashcards_source_id_idx on public.flashcards (source_id);
create index flashcards_assessment_set_id_idx on public.flashcards (assessment_set_id);

create table public.quizzes (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  source_id uuid references public.sources (id) on delete set null,
  production_run_id uuid references public.production_runs (id) on delete set null,
  stage_run_id uuid references public.stage_runs (id) on delete set null,
  assessment_set_id uuid references public.assessment_sets (id) on delete set null,
  item_id uuid,
  subtype text,
  question text not null,
  question_type text not null default 'multiple_choice',
  options jsonb not null default '[]',
  correct_answer text not null,
  -- Randomizable answers: {"correct": [..], "distractors": [{"text", "misconception"}], "show_count": 4}.
  -- options/correct_answer hold one default draw so older readers keep working.
  answer_pool jsonb not null default '{}',
  -- Short-answer grading checklist. Empty for choice questions.
  evaluation_criteria jsonb not null default '[]',
  bloom_level text,
  explanation text,
  difficulty text not null default 'medium',
  citations jsonb not null default '[]',
  origin jsonb not null default '{}',
  created_at timestamptz not null default now(),
  constraint quizzes_bloom_level_check
    check (bloom_level is null or bloom_level in ('remember', 'understand', 'apply', 'analyze')),
  constraint quizzes_question_type_check
    check (
      question_type in (
        'multiple_choice',
        'true_false',
        'short_answer',
        'multiple_select',
        'true_false_correction',
        'matching',
        'ordering',
        'assertion_reason',
        'compare_contrast'
      )
    ),
  constraint quizzes_difficulty_check
    check (difficulty in ('easy', 'medium', 'hard')),
  constraint quizzes_phase_check
    check (phase in ('I', 'II'))
);

create index quizzes_workspace_id_idx on public.quizzes (workspace_id);
create index quizzes_source_id_idx on public.quizzes (source_id);
create index quizzes_assessment_set_id_idx on public.quizzes (assessment_set_id);

create table public.scenarios (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  source_id uuid references public.sources (id) on delete set null,
  production_run_id uuid references public.production_runs (id) on delete set null,
  stage_run_id uuid references public.stage_runs (id) on delete set null,
  assessment_set_id uuid references public.assessment_sets (id) on delete set null,
  item_id uuid,
  subtype text not null default 'decision_prompt',
  title text not null,
  prompt text not null,
  context text,
  evaluation_criteria jsonb not null default '[]',
  rubric jsonb,
  bloom_level text,
  difficulty text not null default 'medium',
  citations jsonb not null default '[]',
  origin jsonb not null default '{}',
  created_at timestamptz not null default now(),
  constraint scenarios_bloom_level_check
    check (bloom_level is null or bloom_level in ('remember', 'understand', 'apply', 'analyze')),
  constraint scenarios_difficulty_check
    check (difficulty in ('easy', 'medium', 'hard')),
  constraint scenarios_phase_check
    check (phase in ('I', 'II'))
);

create index scenarios_workspace_id_idx on public.scenarios (workspace_id);
create index scenarios_source_id_idx on public.scenarios (source_id);
create index scenarios_assessment_set_id_idx on public.scenarios (assessment_set_id);

-- ---------------------------------------------------------------------------
-- Knowledge projects (Forge Knowledge): notes, then drafted assessments
-- ---------------------------------------------------------------------------

create table public.knowledge_projects (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  owner_id uuid not null references auth.users (id) on delete cascade,
  source_id uuid references public.sources (id) on delete restrict,
  title text not null,
  status text not null default 'structuring',
  raw_notes text not null default '',
  notes_filename text,
  notes_mime_type text,
  notes_storage_path text,
  notes_byte_size bigint,
  draft_questions boolean not null default false,
  draft_scenarios boolean not null default false,
  -- Composer instructions shared by every entry in a category: {"<category>": "text"}.
  batch_instructions jsonb not null default '{}',
  structure_run_id uuid references public.production_runs (id) on delete set null,
  draft_run_id uuid references public.production_runs (id) on delete set null,
  visual_run_id uuid references public.production_runs (id) on delete set null,
  error text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint knowledge_projects_status_check
    check (status in ('structuring', 'composing', 'drafting', 'ready', 'failed')),
  constraint knowledge_projects_phase_check
    check (phase in ('I', 'II'))
);

create index knowledge_projects_workspace_id_idx on public.knowledge_projects (workspace_id);
create index knowledge_projects_structure_run_id_idx on public.knowledge_projects (structure_run_id);
create index knowledge_projects_draft_run_id_idx on public.knowledge_projects (draft_run_id);
create index knowledge_projects_visual_run_id_idx on public.knowledge_projects (visual_run_id);

create trigger knowledge_projects_set_updated_at
before update on public.knowledge_projects
for each row
execute function public.set_updated_at();

create table public.knowledge_item_plans (
  id uuid primary key default gen_random_uuid(),
  knowledge_project_id uuid not null references public.knowledge_projects (id) on delete cascade,
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  wiki_entry_id uuid references public.wiki_entries (id) on delete set null,
  item_type text not null,
  enabled boolean not null default true,
  assessment_id uuid,
  -- How a flashcard shows the wiki entry: label/description, image/label, or both.
  layout text not null default 'label_description',
  visual jsonb,
  -- Per-entry author instructions and unsaved composer edits.
  instructions text not null default '',
  draft jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint knowledge_item_plans_type_check
    check (item_type in ('flashcard', 'question', 'scenario')),
  constraint knowledge_item_plans_layout_check
    check (layout in ('label_description', 'image_label', 'image_label_description'))
);

create index knowledge_item_plans_project_idx
on public.knowledge_item_plans (knowledge_project_id);
create unique index knowledge_item_plans_flashcard_entry_key
on public.knowledge_item_plans (knowledge_project_id, wiki_entry_id)
where item_type = 'flashcard' and wiki_entry_id is not null;

create trigger knowledge_item_plans_set_updated_at
before update on public.knowledge_item_plans
for each row
execute function public.set_updated_at();

alter table public.flashcards
  add column knowledge_project_id uuid references public.knowledge_projects (id) on delete set null,
  add column visual jsonb;

alter table public.quizzes
  add column knowledge_project_id uuid references public.knowledge_projects (id) on delete set null,
  add column visual jsonb;

alter table public.scenarios
  add column knowledge_project_id uuid references public.knowledge_projects (id) on delete set null,
  add column visual jsonb;

create index flashcards_knowledge_project_id_idx on public.flashcards (knowledge_project_id);
create index quizzes_knowledge_project_id_idx on public.quizzes (knowledge_project_id);
create index scenarios_knowledge_project_id_idx on public.scenarios (knowledge_project_id);

-- ---------------------------------------------------------------------------
-- Discussion threads (persisted assistant conversations)
-- ---------------------------------------------------------------------------

create table public.discussion_threads (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  user_id uuid not null references auth.users (id) on delete cascade,
  title text not null,
  submode text not null default 'tbs',
  source_id uuid references public.sources (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint discussion_threads_submode_check
    check (submode in ('socratic', 'euclidean', 'tbs')),
  constraint discussion_threads_phase_check
    check (phase in ('I', 'II'))
);

create index discussion_threads_workspace_id_idx
on public.discussion_threads (workspace_id);

create index discussion_threads_user_id_idx
on public.discussion_threads (workspace_id, user_id);

create trigger discussion_threads_set_updated_at
before update on public.discussion_threads
for each row
execute function public.set_updated_at();

create table public.discussion_messages (
  id uuid primary key default gen_random_uuid(),
  thread_id uuid not null references public.discussion_threads (id) on delete cascade,
  role text not null,
  content text not null,
  citations jsonb not null default '[]',
  visual jsonb,
  created_at timestamptz not null default now(),
  constraint discussion_messages_role_check
    check (role in ('user', 'assistant'))
);

create index discussion_messages_thread_id_idx
on public.discussion_messages (thread_id, created_at);

-- ---------------------------------------------------------------------------
-- Quiz results (one finished batch, owned by the student who took it)
-- ---------------------------------------------------------------------------

create table public.quiz_results (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  user_id uuid not null references auth.users (id) on delete cascade,
  knowledge_project_id uuid references public.knowledge_projects (id) on delete set null,
  source_id uuid references public.sources (id) on delete set null,
  title text not null,
  scope text not null,
  correct_count integer not null,
  question_count integer not null,
  answers jsonb not null,
  completed_at timestamptz not null default now(),
  constraint quiz_results_scope_check
    check (scope in ('one_per_term', 'every_variant')),
  constraint quiz_results_counts_check
    check (
      correct_count >= 0
      and question_count > 0
      and correct_count <= question_count
    )
);

create index quiz_results_user_completed_idx
on public.quiz_results (workspace_id, user_id, completed_at desc);

-- ---------------------------------------------------------------------------
-- Atlas Points (per-question progress, exam attempts, score ledger, competition)
-- ---------------------------------------------------------------------------

create table public.question_progress (
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  user_id uuid not null references auth.users (id) on delete cascade,
  quiz_id uuid not null references public.quizzes (id) on delete cascade,
  correct_count integer not null default 0,
  incorrect_count integer not null default 0,
  mastered_at timestamptz,
  last_correct_at timestamptz,
  updated_at timestamptz not null default now(),
  primary key (user_id, quiz_id),
  constraint question_progress_counts_check
    check (correct_count >= 0 and incorrect_count >= 0)
);

create index question_progress_workspace_user_idx
on public.question_progress (workspace_id, user_id);

create table public.exam_attempts (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  user_id uuid not null references auth.users (id) on delete cascade,
  exam_type text not null,
  subject_kind text,
  subject_id uuid,
  subject_name text,
  status text not null default 'in_progress',
  sequence_number integer not null default 1,
  started_at timestamptz not null default now(),
  completed_at timestamptz,
  question_count integer not null,
  correct_count integer not null default 0,
  points_earned integer not null default 0,
  quota_snapshot jsonb not null default '{}'::jsonb,
  questions jsonb not null default '[]'::jsonb,
  constraint exam_attempts_type_check
    check (exam_type in ('full_practice', 'subject', 'practice')),
  constraint exam_attempts_subject_kind_check
    check (subject_kind is null or subject_kind in ('source', 'lesson')),
  constraint exam_attempts_status_check
    check (status in ('in_progress', 'completed', 'abandoned')),
  constraint exam_attempts_counts_check
    check (
      question_count > 0
      and correct_count >= 0
      and correct_count <= question_count
      and points_earned >= 0
    )
);

create index exam_attempts_user_started_idx
on public.exam_attempts (workspace_id, user_id, started_at desc);

create unique index exam_attempts_sequence_uidx
on public.exam_attempts (
  workspace_id,
  user_id,
  exam_type,
  coalesce(subject_kind, ''),
  coalesce(subject_id::text, ''),
  sequence_number
);

create table public.exam_answers (
  id uuid primary key default gen_random_uuid(),
  attempt_id uuid not null references public.exam_attempts (id) on delete cascade,
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  user_id uuid not null references auth.users (id) on delete cascade,
  quiz_id uuid not null references public.quizzes (id) on delete cascade,
  question_index integer not null,
  question text not null,
  options jsonb not null,
  -- Single-choice questions set selected_index.
  -- Multiple-selection questions set selected_indices.
  -- Short answers set response and feedback.
  selected_index integer,
  selected_indices integer[],
  response text,
  feedback text,
  is_correct boolean not null,
  points_awarded integer not null default 0,
  submitted_at timestamptz not null default now(),
  constraint exam_answers_selected_check check (selected_index is null or selected_index >= 0),
  constraint exam_answers_selected_indices_check
    check (selected_indices is null or cardinality(selected_indices) >= 1),
  constraint exam_answers_points_check check (points_awarded >= 0),
  unique (attempt_id, quiz_id)
);

create index exam_answers_user_submitted_idx
on public.exam_answers (workspace_id, user_id, submitted_at desc);

create table public.score_events (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  user_id uuid not null references auth.users (id) on delete cascade,
  quiz_id uuid not null references public.quizzes (id) on delete cascade,
  attempt_id uuid not null references public.exam_attempts (id) on delete cascade,
  answer_id uuid not null references public.exam_answers (id) on delete cascade,
  event_type text not null,
  points integer not null,
  phase text not null default 'I',
  created_at timestamptz not null default now(),
  constraint score_events_type_check
    check (event_type in ('first_correct', 'repeat_correct', 'mastery_bonus')),
  constraint score_events_points_check check (points > 0),
  constraint score_events_phase_check
    check (phase in ('I', 'II')),
  unique (user_id, attempt_id, answer_id, event_type)
);

create index score_events_user_created_idx
on public.score_events (workspace_id, user_id, created_at desc);

create index score_events_workspace_created_idx
on public.score_events (workspace_id, created_at desc);

create table public.competition_settings (
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  starts_at timestamptz not null default now(),
  ends_at timestamptz not null default '2026-12-01 03:00:00+00',
  platoon_goal integer,
  student_access boolean not null default false,
  finalized_at timestamptz,
  final_standings jsonb,
  updated_at timestamptz not null default now(),
  constraint competition_settings_goal_check
    check (platoon_goal is null or platoon_goal > 0),
  constraint competition_settings_window_check
    check (ends_at > starts_at),
  constraint competition_settings_phase_check
    check (phase in ('I', 'II')),
  primary key (workspace_id, phase)
);

-- ---------------------------------------------------------------------------
-- Calendar events (schedule, classes, prac apps, evaluations, deadlines)
-- ---------------------------------------------------------------------------

create table public.calendar_events (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  title text not null,
  kind text not null default 'class',
  event_date date not null,
  start_time time,
  end_time time,
  location text,
  notes text,
  created_by uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint calendar_events_kind_check
    check (kind in ('deadline', 'class', 'prac_app', 'evaluation', 'schedule')),
  constraint calendar_events_time_order_check
    check (start_time is null or end_time is null or end_time >= start_time)
);

create index calendar_events_workspace_date_idx
on public.calendar_events (workspace_id, event_date);

create trigger calendar_events_set_updated_at
before update on public.calendar_events
for each row
execute function public.set_updated_at();

-- One row per student per deadline. Checking a task again keeps the original time.
create table public.calendar_task_completions (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  event_id uuid not null references public.calendar_events (id) on delete cascade,
  user_id uuid not null references auth.users (id) on delete cascade,
  completed_at timestamptz not null default now(),
  constraint calendar_task_completions_event_user_key unique (event_id, user_id)
);

create index calendar_task_completions_user_idx
on public.calendar_task_completions (workspace_id, user_id);

-- ---------------------------------------------------------------------------
-- Lessons (Academy ELO tab: TBS classes, their ELOs, and downloadable
-- materials). Separate from wiki_entries 'elo' rows built by Knowledge runs.
-- ---------------------------------------------------------------------------

create table public.lessons (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  phase text not null default 'I',
  title text not null,
  sort_order integer not null default 0,
  notes text,
  created_by uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint lessons_workspace_title_key unique (workspace_id, title),
  constraint lessons_phase_check
    check (phase in ('I', 'II'))
);

create index lessons_workspace_order_idx
on public.lessons (workspace_id, sort_order);

create trigger lessons_set_updated_at
before update on public.lessons
for each row
execute function public.set_updated_at();

create table public.lesson_objectives (
  id uuid primary key default gen_random_uuid(),
  lesson_id uuid not null references public.lessons (id) on delete cascade,
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  position integer not null,
  text text not null,
  code text,
  is_async boolean not null default false,
  created_at timestamptz not null default now(),
  constraint lesson_objectives_lesson_position_key unique (lesson_id, position)
);

create index lesson_objectives_workspace_idx
on public.lesson_objectives (workspace_id);

create table public.lesson_resources (
  id uuid primary key default gen_random_uuid(),
  lesson_id uuid not null references public.lessons (id) on delete cascade,
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  kind text not null,
  label text not null,
  position integer not null default 0,
  url text,
  storage_path text,
  filename text,
  mime_type text,
  file_size_bytes bigint,
  index_status text not null default 'pending',
  index_error text,
  created_by uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint lesson_resources_kind_check check (kind in ('file', 'link')),
  constraint lesson_resources_shape_check check (
    (kind = 'file' and storage_path is not null and filename is not null)
    or (kind = 'link' and url is not null and url like 'https://%')
  ),
  constraint lesson_resources_index_status_check
    check (index_status in ('pending', 'indexing', 'ready', 'failed', 'skipped'))
);

create index lesson_resources_lesson_idx
on public.lesson_resources (lesson_id, position);

create index lesson_resources_workspace_idx
on public.lesson_resources (workspace_id);

create trigger lesson_resources_set_updated_at
before update on public.lesson_resources
for each row
execute function public.set_updated_at();

create table public.lesson_chunks (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces (id) on delete cascade,
  lesson_id uuid not null references public.lessons (id) on delete cascade,
  resource_id uuid references public.lesson_resources (id) on delete cascade,
  objective_id uuid references public.lesson_objectives (id) on delete cascade,
  kind text not null,
  sequence_index integer not null default 0,
  text text not null,
  locator jsonb not null default '{}',
  embedding extensions.vector(1536),
  created_at timestamptz not null default now(),
  constraint lesson_chunks_kind_check check (kind in ('objective', 'file_text'))
);

create index lesson_chunks_lesson_idx on public.lesson_chunks (lesson_id);
create index lesson_chunks_resource_idx on public.lesson_chunks (resource_id);
create index lesson_chunks_workspace_idx on public.lesson_chunks (workspace_id);
create index lesson_chunks_embedding_idx
on public.lesson_chunks using hnsw (embedding extensions.vector_cosine_ops);

-- A Discussions thread can focus on one class ("Discuss this class").
alter table public.discussion_threads
  add column lesson_id uuid references public.lessons (id) on delete set null;

-- A knowledge project belongs to one book, one class, or neither when the
-- question pack names a class on each question. Both set is forbidden.
-- Practice questions on a class are quiz rows with lesson_id set and no book.
alter table public.knowledge_projects
  add column lesson_id uuid references public.lessons (id) on delete restrict;

alter table public.knowledge_projects
  add constraint knowledge_projects_home_check check (source_id is null or lesson_id is null);

create index knowledge_projects_lesson_id_idx
on public.knowledge_projects (lesson_id);

alter table public.quizzes
  add column lesson_id uuid references public.lessons (id) on delete set null;

create index quizzes_lesson_id_idx on public.quizzes (lesson_id);

-- An ELO discussion stores the wiki question. The expected answer stays on the entry.
alter table public.discussion_threads
  add column wiki_entry_id uuid references public.wiki_entries (id) on delete set null;

-- All sources searches every document in the thread's phase. It cannot also pin one book.
alter table public.discussion_threads
  add column all_sources boolean not null default false;

alter table public.discussion_threads
  add constraint discussion_threads_all_sources_check
  check (all_sources = false or source_id is null);

-- Academy catalog and discussion lists filter workspace_id together with phase.
create index sources_workspace_phase_idx on public.sources (workspace_id, phase);
create index artifacts_workspace_phase_idx on public.artifacts (workspace_id, phase);
create index wiki_entries_workspace_phase_idx on public.wiki_entries (workspace_id, phase);
create index flashcards_workspace_phase_idx on public.flashcards (workspace_id, phase);
create index quizzes_workspace_phase_idx on public.quizzes (workspace_id, phase);
create index scenarios_workspace_phase_idx on public.scenarios (workspace_id, phase);
create index knowledge_projects_workspace_phase_idx on public.knowledge_projects (workspace_id, phase);
create index lessons_workspace_phase_idx on public.lessons (workspace_id, phase);
create index discussion_threads_workspace_phase_idx on public.discussion_threads (workspace_id, phase);
create index score_events_workspace_phase_idx on public.score_events (workspace_id, phase);

-- ---------------------------------------------------------------------------
-- RAG match helpers (service role only; tenancy via p_workspace_id)
-- ---------------------------------------------------------------------------

create or replace function public.match_ndr_segments(
  query_embedding extensions.vector(1536),
  p_workspace_id uuid,
  match_threshold double precision default 0.3,
  match_count integer default 8,
  p_source_ids uuid[] default null,
  p_phase text default null
)
returns table (
  id uuid,
  source_id uuid,
  sequence_index integer,
  kind text,
  text text,
  locator jsonb,
  chapter_title text,
  chapter_sequence integer,
  similarity double precision
)
language sql
stable
set search_path = public, extensions
as $$
  select
    s.id,
    s.source_id,
    s.sequence_index,
    s.kind,
    s.text,
    s.locator,
    c.title as chapter_title,
    c.sequence_index as chapter_sequence,
    1 - (s.embedding <=> query_embedding) as similarity
  from public.ndr_segments s
  left join lateral (
    select dc.title, dc.sequence_index
    from public.document_chapters dc
    where dc.source_id = s.source_id
      and s.id = any (dc.segment_ids)
    limit 1
  ) c on true
  where s.workspace_id = p_workspace_id
    and s.embedding is not null
    and (p_source_ids is null or s.source_id = any (p_source_ids))
    and (
      p_phase is null
      or exists (
        select 1 from public.sources src
        where src.id = s.source_id and src.phase = p_phase
      )
    )
    and 1 - (s.embedding <=> query_embedding) >= match_threshold
  order by s.embedding <=> query_embedding
  limit match_count;
$$;

create or replace function public.match_wiki_entries(
  query_embedding extensions.vector(1536),
  p_workspace_id uuid,
  match_threshold double precision default 0.3,
  match_count integer default 6,
  p_phase text default null
)
returns table (
  id uuid,
  preferred_label text,
  canonical_slug text,
  definition text,
  importance text,
  similarity double precision
)
language sql
stable
set search_path = public, extensions
as $$
  select
    w.id,
    w.preferred_label,
    w.canonical_slug,
    w.definition,
    w.importance,
    1 - (w.embedding <=> query_embedding) as similarity
  from public.wiki_entries w
  where w.workspace_id = p_workspace_id
    and w.embedding is not null
    and w.status = 'canonical'
    and w.entry_kind <> 'elo'
    and (p_phase is null or w.phase = p_phase)
    and 1 - (w.embedding <=> query_embedding) >= match_threshold
  order by w.embedding <=> query_embedding
  limit match_count;
$$;

create or replace function public.match_lesson_chunks(
  query_embedding extensions.vector(1536),
  p_workspace_id uuid,
  match_threshold double precision default 0.3,
  match_count integer default 6,
  p_lesson_ids uuid[] default null,
  p_phase text default null
)
returns table (
  id uuid,
  lesson_id uuid,
  resource_id uuid,
  objective_id uuid,
  kind text,
  sequence_index integer,
  text text,
  locator jsonb,
  lesson_title text,
  resource_label text,
  filename text,
  similarity double precision
)
language sql
stable
set search_path = public, extensions
as $$
  select
    ch.id,
    ch.lesson_id,
    ch.resource_id,
    ch.objective_id,
    ch.kind,
    ch.sequence_index,
    ch.text,
    ch.locator,
    l.title as lesson_title,
    r.label as resource_label,
    r.filename,
    1 - (ch.embedding <=> query_embedding) as similarity
  from public.lesson_chunks ch
  join public.lessons l on l.id = ch.lesson_id
  left join public.lesson_resources r on r.id = ch.resource_id
  where ch.workspace_id = p_workspace_id
    and ch.embedding is not null
    and (p_lesson_ids is null or ch.lesson_id = any (p_lesson_ids))
    and (p_phase is null or l.phase = p_phase)
    and 1 - (ch.embedding <=> query_embedding) >= match_threshold
  order by ch.embedding <=> query_embedding
  limit match_count;
$$;
