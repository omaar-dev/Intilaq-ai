from Application.use_cases.initialize_workspace import InitializeWorkspaceUseCase
from Application.use_cases.cleanup_workspace import CleanupWorkspaceUseCase

from dtos.transcription_context import TranscriptionContext
from Application.use_cases.compress_video import CompressVideoUseCase
from Application.use_cases.extract_audio import ExtractAudioUseCase
from Application.use_cases.inspect_media import InspectMediaUseCase
from Application.use_cases.load_media import LoadMediaUseCase
from Application.use_cases.normalize_audio import NormalizeAudioUseCase
from Application.use_cases.save_transcript import SaveTranscriptUseCase
from Application.use_cases.transcribe_audio import TranscribeAudioUseCase
from Application.use_cases.validate_media import ValidateMediaUseCase
from Application.use_cases.validate_transcript import ValidateTranscriptUseCase
from Application.use_cases.load_question import LoadQuestionUseCase


class TranscriptionWorkflow: 

    def __init__(
            self , 
            load_media: LoadMediaUseCase,
            inspect_media: InspectMediaUseCase,
            validate_media: ValidateMediaUseCase,
            compress_video: CompressVideoUseCase,
            extract_audio: ExtractAudioUseCase,
            normalize_audio: NormalizeAudioUseCase,
            transcribe_audio: TranscribeAudioUseCase,
            validate_transcript: ValidateTranscriptUseCase,
            save_transcript: SaveTranscriptUseCase,
            workspace_cleaner: CleanupWorkspaceUseCase,
            initialize_workspace: InitializeWorkspaceUseCase,
            load_question: LoadQuestionUseCase
    ):
        self._load_media = load_media
        self._inspect_media = inspect_media
        self._validate_media = validate_media
        self._compress_video = compress_video
        self._extract_audio = extract_audio
        self._normalize_audio = normalize_audio
        self._transcribe_audio = transcribe_audio
        self._validate_transcript = validate_transcript
        self._save_transcript = save_transcript
        self._workspace_cleaner = workspace_cleaner
        self._initialize_workspace = initialize_workspace
        self._load_question = load_question

    async def execute(self,context: TranscriptionContext) -> None:

        try:
            context = await self._initialize_workspace.execute(context)


            context = await self._load_media.execute(context)

            context = await self._inspect_media.execute(context)

            context = await self._validate_media.execute(context)

            if context.event.media_type == "video":

                context = await self._compress_video.execute(context)

                context = await self._extract_audio.execute(context)

            else:

                context.extracted_audio = context.original_video

            context = await self._normalize_audio.execute(context)

            context = await self._transcribe_audio.execute(context)

            context = await self._validate_transcript.execute(context)

            context = await self._load_question.execute(context)

            await self._save_transcript.execute(context)

        finally:
            if getattr(context, "workspace", None):
                await self._workspace_cleaner.execute(context)