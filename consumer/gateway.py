import asyncio
import random


async def emulate_payment_gateway() -> bool:
    await asyncio.sleep(random.uniform(2.0, 5.0))
    return random.random() < 0.9
