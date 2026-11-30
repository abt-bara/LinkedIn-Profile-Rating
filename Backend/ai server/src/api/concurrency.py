"""Shared asyncio semaphore for bounding concurrent LLM evaluations."""
import asyncio
import os

MAX_CONCURRENT = int(os.getenv("MAX_CONCURRENT_EVALS", "3"))
semaphore = asyncio.Semaphore(MAX_CONCURRENT)
