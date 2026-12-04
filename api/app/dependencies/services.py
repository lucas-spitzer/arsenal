from typing import Annotated

from fastapi import Depends

from app.config import Settings, get_settings
from app.repositories.artifacts import ArtifactRepository
from app.repositories.assessments import AssessmentRepository
from app.repositories.atlas import AtlasRepository
from app.repositories.calendar_events import CalendarEventRepository, CalendarTaskCompletionRepository
from app.repositories.discussions import DiscussionRepository
from app.repositories.document_chapters import DocumentChapterRepository
from app.repositories.lessons import LessonRepository
from app.repositories.narration_segments import NarrationSegmentRepository
from app.repositories.ndr_segments import NdrSegmentRepository
from app.repositories.production_runs import ProductionRunRepository
from app.repositories.quiz_results import QuizResultRepository
from app.repositories.retrieval import RetrievalRepository
from app.repositories.sources import SourceRepository
from app.repositories.stage_runs import StageRunRepository
from app.repositories.stage_settings import StageSettingsRepository
from app.repositories.stages import StageRepository
from app.repositories.study_materials import StudyMaterialRepository
from app.repositories.knowledge_projects import KnowledgeProjectRepository
from app.repositories.wiki_entries import WikiEntryRepository
from app.repositories.wiki_ingest_batches import WikiIngestBatchRepository
from app.repositories.workspaces import WorkspaceRepository
from app.qngen.quiz_authoring import QuizAuthoringService
from app.services.assistant import AssistantService
from app.services.atlas import AtlasService
from app.services.knowledge_projects import KnowledgeProjectService
from app.services.lesson_index_queue import LessonIndexQueue
from app.services.retrieval import RetrievalService
from app.services.supabase_rest import SupabaseRestClient
from app.services.supabase_storage import SupabaseStorageClient
from app.services.wiki_authoring import WikiAuthoringService


def get_supabase_rest_client(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SupabaseRestClient:
    return SupabaseRestClient(settings)


def get_supabase_storage_client(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SupabaseStorageClient:
    return SupabaseStorageClient(settings)


def get_workspace_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> WorkspaceRepository:
    return WorkspaceRepository(db)


def get_stage_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> StageRepository:
    return StageRepository(db)


def get_stage_settings_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> StageSettingsRepository:
    return StageSettingsRepository(db)


def get_source_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> SourceRepository:
    return SourceRepository(db)


def get_production_run_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> ProductionRunRepository:
    return ProductionRunRepository(db)


def get_stage_run_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> StageRunRepository:
    return StageRunRepository(db)


def get_ndr_segment_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> NdrSegmentRepository:
    return NdrSegmentRepository(db)


def get_narration_segment_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> NarrationSegmentRepository:
    return NarrationSegmentRepository(db)


def get_document_chapter_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> DocumentChapterRepository:
    return DocumentChapterRepository(db)


def get_wiki_entry_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> WikiEntryRepository:
    return WikiEntryRepository(db)


def get_artifact_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> ArtifactRepository:
    return ArtifactRepository(db)


def get_knowledge_project_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> KnowledgeProjectRepository:
    return KnowledgeProjectRepository(db)


def get_study_material_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> StudyMaterialRepository:
    return StudyMaterialRepository(db)


def get_assessment_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> AssessmentRepository:
    return AssessmentRepository(db)


def get_quiz_authoring_service(
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
) -> QuizAuthoringService:
    return QuizAuthoringService(assessments)


def get_retrieval_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> RetrievalRepository:
    return RetrievalRepository(db)


def get_retrieval_service(
    repository: Annotated[RetrievalRepository, Depends(get_retrieval_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RetrievalService:
    return RetrievalService(
        repository,
        threshold=settings.assistant.match_threshold,
        segment_count=settings.assistant.segment_count,
        wiki_count=settings.assistant.wiki_count,
        lesson_count=settings.assistant.lesson_count,
    )


def get_wiki_ingest_batch_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> WikiIngestBatchRepository:
    return WikiIngestBatchRepository(db)


def get_knowledge_project_service(
    projects: Annotated[KnowledgeProjectRepository, Depends(get_knowledge_project_repository)],
    production_runs: Annotated[ProductionRunRepository, Depends(get_production_run_repository)],
    batches: Annotated[WikiIngestBatchRepository, Depends(get_wiki_ingest_batch_repository)],
    wiki_entries: Annotated[WikiEntryRepository, Depends(get_wiki_entry_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> KnowledgeProjectService:
    return KnowledgeProjectService(
        projects=projects,
        production_runs=production_runs,
        batches=batches,
        wiki_entries=wiki_entries,
        settings=settings,
    )


def get_wiki_authoring_service(
    wiki_entries: Annotated[WikiEntryRepository, Depends(get_wiki_entry_repository)],
    batches: Annotated[WikiIngestBatchRepository, Depends(get_wiki_ingest_batch_repository)],
    production_runs: Annotated[ProductionRunRepository, Depends(get_production_run_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> WikiAuthoringService:
    return WikiAuthoringService(
        wiki_entries=wiki_entries,
        batches=batches,
        production_runs=production_runs,
        settings=settings,
    )


def get_quiz_result_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> QuizResultRepository:
    return QuizResultRepository(db)


def get_discussion_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> DiscussionRepository:
    return DiscussionRepository(db)


def get_calendar_event_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> CalendarEventRepository:
    return CalendarEventRepository(db)


def get_calendar_task_completion_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> CalendarTaskCompletionRepository:
    return CalendarTaskCompletionRepository(db)


def get_lesson_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> LessonRepository:
    return LessonRepository(db)


def get_lesson_index_queue(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LessonIndexQueue:
    return LessonIndexQueue(settings)


def get_assistant_service(
    retrieval: Annotated[RetrievalService, Depends(get_retrieval_service)],
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AssistantService:
    return AssistantService(
        retrieval=retrieval,
        assessments=assessments,
        chat_model=settings.assistant.chat_model,
    )


def get_atlas_repository(
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
) -> AtlasRepository:
    return AtlasRepository(db)


def get_atlas_service(
    atlas: Annotated[AtlasRepository, Depends(get_atlas_repository)],
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
    sources: Annotated[SourceRepository, Depends(get_source_repository)],
    lessons: Annotated[LessonRepository, Depends(get_lesson_repository)],
    db: Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AtlasService:
    return AtlasService(
        atlas=atlas,
        assessments=assessments,
        sources=sources,
        lessons=lessons,
        db=db,
        settings=settings,
    )
