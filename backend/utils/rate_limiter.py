import asyncio
import time

class AsyncRateLimiter:
    def __init__(self, rate: int, per_seconds: int):
        self.rate = rate
        self.per_seconds = per_seconds
        self.allowance = rate
        self.last_check = time.monotonic()
        self.lock = asyncio.Lock()

    async def acquire(self):
        async with self.lock:
            current = time.monotonic()
            elapsed = current - self.last_check
            self.last_check = current

            self.allowance += elapsed * (self.rate / self.per_seconds)
            if self.allowance > self.rate:
                self.allowance = self.rate

            if self.allowance < 1.0:
                wait_time = (1.0 - self.allowance) * (self.per_seconds / self.rate)
                await asyncio.sleep(wait_time)
                self.allowance = 0
            else:
                self.allowance -= 1.0