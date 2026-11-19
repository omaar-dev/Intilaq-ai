from Application.use_cases.initialize_workspace_use_case import InitializeWorkspaceUseCase
from Application.use_cases.cleanup_workspace_use_case import CleanupWorkspaceUseCase
from dtos.transcription_context import TranscriptionContext
from Application.use_cases.compress_video_use_case import CompressVideoUseCase
from Application.use_cases.extract_audio_use_case import ExtractAudioUseCase
from Application.use_cases.inspect_media_use_case import InspectMediaUseCase
from Application.use_cases.normalize_audio_use_case import NormalizeAudioUseCase
from Application.use_cases.transcribe_audio_use_case import TranscribeAudioUseCase
from Application.use_cases.validate_media_use_case import ValidateMediaUseCase
from Application.use_cases.validate_transcript_use_case import ValidateTranscriptUseCase
from Domain.contracts.load_media_protocol import LoadMediaProtocol
from Domain.contracts.load_question_protocol import LoadQuestionProtocol
from Domain.contracts.save_transcript_protocol import SaveTranscriptProtocol

from opentelemetry import trace

tracer = trace.get_tracer("intilaqai.speech.workflow")

class TranscriptionWorkflow:

    def __init__(
        self,
        load_media: LoadMediaProtocol,
        save_transcript: SaveTranscriptProtocol,
        load_question: LoadQuestionProtocol,
        inspect_media: InspectMediaUseCase,
        validate_media: ValidateMediaUseCase,
        extract_audio: ExtractAudioUseCase,
        normalize_audio: NormalizeAudioUseCase,
        transcribe_audio: TranscribeAudioUseCase,
        validate_transcript: ValidateTranscriptUseCase,
        workspace_cleaner: CleanupWorkspaceUseCase,
        initialize_workspace: InitializeWorkspaceUseCase,
    ):
        self._load_media = load_media
        self._load_question = load_question
        self._save_transcript = save_transcript
        self._inspect_media = inspect_media
        self._validate_media = validate_media
        self._extract_audio = extract_audio
        self._normalize_audio = normalize_audio
        self._transcribe_audio = transcribe_audio
        self._validate_transcript = validate_transcript
        self._workspace_cleaner = workspace_cleaner
        self._initialize_workspace = initialize_workspace

    async def execute(self, context: TranscriptionContext) -> None:

        with tracer.start_as_current_span(
            "speech.transcription.workflow"
        ) as span:

            span.set_attribute(
                "speech.media.type",
                context.event.media_type,
            )

            try:
                context = await self._initialize_workspace.execute(context)

                context = await self._load_media.execute(context)

                context = await self._inspect_media.execute(context)

                context = await self._validate_media.execute(context)

                if context.event.media_type == "video":
                    context = await self._extract_audio.execute(context)
                else:
                    context.extracted_audio = context.original_video

                context = await self._normalize_audio.execute(context)

                context = await self._transcribe_audio.execute(context)

                context = await self._validate_transcript.execute(context)

                context = await self._load_question.execute(context)

                await self._save_transcript.execute(context)

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    trace.Status(
                        trace.StatusCode.ERROR,
                        description=str(exc),
                    )
                )
                raise

            finally:
                if getattr(context, "workspace", None):
                    await self._workspace_cleaner.execute(context)