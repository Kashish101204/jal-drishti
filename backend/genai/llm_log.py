"""Logging every LLM call to the llm_log table (F16, blueprint §8.1, §4.2).

§8.1: "Every call is logged to llm_log (prompt hash, output hash, validation result, latency)".
Only SHA-256 hashes are stored, never the text, so the log holds no prompt or answer content. The
hashes still show whether two calls got the same input or gave the same answer.
"""

from __future__ import annotations

import hashlib
import sqlite3

from backend import store


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def log_llm_call(
    conn: sqlite3.Connection,
    *,
    ts: int,
    task: str,
    system: str,
    user: str,
    output: str | None,
    validation_passed: bool | None,
    latency_ms: int | None,
    model: str | None,
) -> None:
    """One row per call, committed at once so it survives a later crash."""
    store.insert_llm_log(
        conn,
        ts=ts,
        task=task,
        prompt_hash=sha256_hex(system + "\n\n" + user),
        output_hash=sha256_hex(output) if output is not None else None,
        validation_passed=validation_passed,
        latency_ms=latency_ms,
        model=model,
    )
    conn.commit()
