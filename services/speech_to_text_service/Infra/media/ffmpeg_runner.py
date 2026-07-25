from __future__ import annotations

import asyncio

from asyncio.subprocess import PIPE

class MediaProcessError(RuntimeError):        
     """Raised when FFmpeg/FFprobe execution fails."""

class FFmpegRunner: 

    def __init__(self , timeout: int = 1200): 
        self.timeout = timeout

    async def run (self , command : list[str])-> bytes: 

        process  = await asyncio.create_subprocess_exec(
            *command,
            stdout=PIPE,
            stderr = PIPE
        )

        try: 
            stdout,stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=self.timeout,
            )

        except asyncio.TimeoutError:
                process.kill()
                await process.wait()

                raise MediaProcessError(
                f"Command timed out after {self.timeout} seconds.")
        

        if process.returncode !=0: 
             raise MediaProcessError(
                stderr.decode(errors="ignore")
            )

        return stdout
    

