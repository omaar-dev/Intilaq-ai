# from Application.handlers import 
from Infra.stream_client import RedisStreamClient
from Infra.mongodb import get_hr_interview_session_repo, get_hr_media_repo, get_interview_client_repo, get_interview_media_repo , get_interview_session_repo, get_processed_repo
from redis.asyncio import Redis
from Core.config import settings 
from Core.logging.logging_config import configure_logging
from Infra.redis_client import get_redis
from Application.mappers.event_mapper import EventMapper
from Domain.policies.retry_policy import RetryPolicy
from Infra.media.ffmpeg_audio_extractor import FFmpegAudioExtractor
from Infra.media.ffmpeg_audio_normalizer import FFmpegAudioNormalizer
from Infra.media.ffmpeg_runner import FFmpegRunner
from Infra.media.ffmpeg_video_compressor import FfmpegVideoCompressor
from Infra.media.ffprobe_media_inspector import FFprobeMediaInspector
from Infra.media.temp_file_manager import TempFileManager
from Infra.whisper.whisper_model_provider import WhisperModelProvider
from Infra.whisper.whisper_transcriber import WhisperTranscriber
from Application.use_cases.cleanup_workspace_use_case import CleanupWorkspaceUseCase
from Application.use_cases.compress_video_use_case import CompressVideoUseCase
from Application.use_cases.extract_audio_use_case import ExtractAudioUseCase
from Application.use_cases.inspect_media_use_case import InspectMediaUseCase
from Application.use_cases.load_media_use_case import LoadMediaUseCase 
from Application.use_cases.load_hr_media_use_case import LoadHRMediaUseCase
from Application.use_cases.normalize_audio_use_case import NormalizeAudioUseCase
from Application.use_cases.save_interview_transcript_use_case import SaveInterviewTranscriptUseCase
from Application.use_cases.transcribe_audio_use_case import TranscribeAudioUseCase
from Application.use_cases.validate_media_use_case import ValidateMediaUseCase
from Application.use_cases.validate_transcript_use_case import ValidateTranscriptUseCase
from Application.workflows.transcription_workflow import TranscriptionWorkflow
from Application.handlers.speech_handler import SpeechHandler
from Application.use_cases.initialize_workspace_use_case import InitializeWorkspaceUseCase
from Application.use_cases.load_hr_interview_question_use_case import LoadHRQuestionUseCase
from Application.use_cases.load_interview_question_use_case import LoadInterviewQuestionUseCase
from Application.use_cases.save_client_transcript_use_case import SaveClientTranscriptUseCase
from observability.tracing import initialize_tracing
from observability.instrumentation.redis import instrument_redis
from observability.instrumentation.mongodb import instrument_mongodb
from observability.instrumentation.httpx import instrument_httpx
from observability.metrics import initialize_metrics



async def bootstrap():

    configure_logging(service_name=settings.SERVICE_NAME)

    initialize_tracing()
    initialize_metrics()
    instrument_redis()
    instrument_httpx()
    instrument_mongodb()   
    

    # ---- Infra ----
    processed_repo = await get_processed_repo()

    interview_media_repo = await get_interview_media_repo()

    interview_session_repo = await get_interview_session_repo()

    hr_interview_session_repo = await  get_hr_interview_session_repo()
                        
    client_session_repo = await  get_interview_client_repo()
                        
    hr_media_repo = await  get_hr_media_repo()



    runner=FFmpegRunner()
    extractor=FFmpegAudioExtractor(runner)
    normalizer=FFmpegAudioNormalizer(runner)
    media_inspect=FFprobeMediaInspector(runner)
    temp_file_manager=TempFileManager()

    provider = WhisperModelProvider()

    speech_recognizer = WhisperTranscriber(
        provider.get_model()
    )

    load_interview_media = LoadMediaUseCase(interview_media_repo) 
    load_hr_media = LoadHRMediaUseCase(hr_media_repo) 

    save_interview_transcript = SaveInterviewTranscriptUseCase(interview_session_repo)
    save_client_transcript = SaveClientTranscriptUseCase(client_session_repo)


    load_interview_question = LoadInterviewQuestionUseCase(interview_session_repo)
    load_hr_interview_question = LoadHRQuestionUseCase( hr_interview_session_repo,client_session_repo )



    extract_audio = ExtractAudioUseCase(extractor)
    inspect_media = InspectMediaUseCase(media_inspect)
    normalize_audio = NormalizeAudioUseCase(normalizer)
    transcribe_audio = TranscribeAudioUseCase(speech_recognizer)
    validate_media = ValidateMediaUseCase()
    validate_transcript = ValidateTranscriptUseCase()
    cleanup_workspace = CleanupWorkspaceUseCase(temp_file_manager)
    initialize_workspace = InitializeWorkspaceUseCase(temp_manager=temp_file_manager)
    




    interview_workflow = TranscriptionWorkflow(
        load_media = load_interview_media,
        load_question = load_interview_question,
        save_transcript = save_interview_transcript , 
        inspect_media = inspect_media,
        validate_media = validate_media,
        extract_audio = extract_audio,          
        normalize_audio = normalize_audio,
        transcribe_audio = transcribe_audio,
        validate_transcript = validate_transcript,
        workspace_cleaner=cleanup_workspace , 
        initialize_workspace = initialize_workspace ,      
    )


    hr_workflow = TranscriptionWorkflow(
        load_media = load_hr_media,
        load_question = load_hr_interview_question,
        save_transcript = save_client_transcript , 
        inspect_media = inspect_media,
        validate_media = validate_media,
        extract_audio = extract_audio,          
        normalize_audio = normalize_audio,
        transcribe_audio = transcribe_audio,
        validate_transcript = validate_transcript,
        workspace_cleaner=cleanup_workspace , 
        initialize_workspace = initialize_workspace ,      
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

            "whisper.requested": (
                EventMapper.to_whisper_event,
                interview_workflow,
               
            ),

                
            "interview.answer.submitted": (
                EventMapper.to_interview_answer_submitted,
                hr_workflow, 
                
            ),

    }
  
    # ---- Handler ----

    handler = SpeechHandler(
        routes=routes,
        retry_policy=retry_policy,
        processed_repo=processed_repo,
        consumer_name=settings.SERVICE_NAME,
    )

    return {
        "handler": handler,
        "stream": stream,
    }