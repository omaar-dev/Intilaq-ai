
import os
from pathlib import Path
from fastapi import UploadFile
from backend.core.base_service import TraceableService

class MediaValidationService(TraceableService):
    AllOWED_EXTENSIONS = {
        ".mp3",
        ".wav",
        ".webm",
        ".m4a",
        ".mp4"
    }

    ALLOWED_CONTENT_TYPES = {
        "audio/mpeg",
        "audio/wav",
        "audio/webm",
        "audio/mp4",
        "video/mp4",
        "video/webm",
    }

    MAX_FILE_SIZE = 50 * 1024 * 1024 

    async def validate_file_exists(self , file: UploadFile) -> None:
        if file is None : 
            raise ValueError("No file was provided.") 
        
    async def validate_filename(self , file: UploadFile)-> None:
        if not file.filename :
            raise ValueError("File name is missing.")
        
    async def validate_extension(self , file:UploadFile) -> None : 
        extension = Path(file.filename).suffix.lower()

        if extension not in self.AllOWED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file extension '{extension}'."
                f"Allowed extensions are :{sorted(self.AllOWED_EXTENSIONS)}"

            )
        

    async def validate_content_type(self , file:UploadFile)-> None:
        if file.content_type not in self.ALLOWED_CONTENT_TYPES:
            raise ValueError ( 
                f"Unsupported content type '{file.content_type}.'"
                f"Allowed content types are:"
                f"{sorted(self.ALLOWED_CONTENT_TYPES)}"
            )
        ## validate file size without loading the entire file into memory 
    async def validate_file_size(self , file:UploadFile)-> None:
        current_position = file.file.tell()

        try: 
            file.file.seek(0 ,os.SEEK_END )
            size = file.file.tell()
            file.file.seek(current_position)
        except Exception as e :
            raise ValueError(
                f"Unable to determine file size: {str(e)}"
            )
        if size == 0 : 
            raise ValueError(
                "Uploaded file is empty."

            )
        if size > self.MAX_FILE_SIZE:
            raise ValueError(
                f"File size exceeds the maximum allowed size."
                f"({self.MAX_FILE_SIZE // (1024 * 1024)} MB)."
            )
        

    async def validate (self , file: UploadFile)-> None: 
            await self.validate_file_exists(file)
            await self.validate_filename(file)
            await self.validate_extension(file)
            await self.validate_content_type(file)
            await self.validate_file_size(file)


            