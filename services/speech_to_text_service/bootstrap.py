# from Application.handlers import 
from Infra.stream_client import RedisStreamClient
from Infra.mongodb import get_interview_media_repo , get_interview_session_repo
from redis.asyncio import Redis
from Core.config import settings 
from Core.logging_config import configure_logging
from Infra.redis_client import get_redis
from Application.mappers.event_mapper import EventMapper
from Domain.policies.retry_policy import RetryPolicy
from Infra.media.ffmpeg_audio_extractor import FFmpegAudioExtractor
from Infra.media.ffmpeg_audio_normalizer import FFmpegAudioNormalizer
from Infra.media.ffmpeg_runner import FFmpegRunner
from Infra.media.ffmpeg_video_compressor import FfmpegVideoCompressor
from Infra.media.ffprobe_media_inspector import FFprobeMediaInspector
from Infra.media.temp_file_manager import TempFileManager
# from Infra.media.workspace_cleaner import WorkspaceCleaner
from Infra.whisper.whisper_model_provider import WhisperModelProvider
from Infra.whisper.whisper_transcriber import WhisperTranscriber
from Application.use_cases.cleanup_workspace import CleanupWorkspaceUseCase
from Application.use_cases.compress_video import CompressVideoUseCase
from Application.use_cases.extract_audio import ExtractAudioUseCase
from Application.use_cases.inspect_media import InspectMediaUseCase
from Application.use_cases.load_media import LoadMediaUseCase
from Application.use_cases.normalize_audio import NormalizeAudioUseCase
from Application.use_cases.save_transcript import SaveTranscriptUseCase
from Application.use_cases.transcribe_audio import TranscribeAudioUseCase
from Application.use_cases.validate_media import ValidateMediaUseCase
from Application.use_cases.validate_transcript import ValidateTranscriptUseCase

from Application.workflows.transcription_workflow import TranscriptionWorkflow
from Application.handlers.speech_handler import SpeechHandler
from Application.use_cases.initialize_workspace import InitializeWorkspaceUseCase
from Application.use_cases.load_question import LoadQuestionUseCase



async def bootstrap():
    configure_logging("speech_to_text_service")

    # ---- Infra ----

    media_repo = await get_interview_media_repo()
    interview_session = await get_interview_session_repo()

    runner=FFmpegRunner()
    extractor=FFmpegAudioExtractor(runner)
    normalizer=FFmpegAudioNormalizer(runner)
    compressor=FfmpegVideoCompressor(runner) 
    media_inspect=FFprobeMediaInspector(runner)
    temp_file_manager=TempFileManager()
    # cleaner=WorkspaceCleaner()

    provider = WhisperModelProvider()

    speech_recognizer = WhisperTranscriber(
        provider.get_model()
    )

    load_media = LoadMediaUseCase(media_repo)
    compress_video = CompressVideoUseCase(compressor)
    extract_audio = ExtractAudioUseCase(extractor)
    inspect_media = InspectMediaUseCase(media_inspect)
    normalize_audio = NormalizeAudioUseCase(normalizer)
    save_transcript = SaveTranscriptUseCase(interview_session)
    transcribe_audio = TranscribeAudioUseCase(speech_recognizer)
    validate_media = ValidateMediaUseCase()
    validate_transcript = ValidateTranscriptUseCase()
    cleanup_workspace = CleanupWorkspaceUseCase(temp_file_manager)
    initialize_workspace = InitializeWorkspaceUseCase(temp_manager=temp_file_manager)
    load_question = LoadQuestionUseCase(interview_session)
    workflow = TranscriptionWorkflow(
        load_media = load_media,
        inspect_media = inspect_media,
        validate_media = validate_media,
        compress_video = compress_video,
        extract_audio = extract_audio,          
        normalize_audio = normalize_audio,
        transcribe_audio = transcribe_audio,
        validate_transcript = validate_transcript,
        save_transcript = save_transcript , 
        workspace_cleaner=cleanup_workspace , 
        initialize_workspace = initialize_workspace ,
        load_question = load_question
        
    )


    redis = await get_redis()
    stream = RedisStreamClient(redis)
    await stream.ensure_group()
    

    retry_policy = RetryPolicy(
        max_attempts=1,
        dlq=None,
    )

   
    # ---- Routes ----
    routes = {
        "interview.answer.submitted": (
            EventMapper.to_whisper_event,
            workflow,
        )
    }
  
    # ---- Handler ----

    handler = SpeechHandler(
        routes=routes,
        retry_policy=retry_policy,
    )

    return {
        "handler": handler,
        "stream": stream,
    }