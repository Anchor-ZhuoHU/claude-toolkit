"""Say how full the context window is, and ask for /my-compact before it fills up.

From 85% on, every message the user sends gets the current reading. At 90%, Claude is asked once to
run /my-compact, while there is still room for it. Nothing is ever blocked.

It runs on two events. UserPromptSubmit fires when the user sends a message. PostToolBatch fires
between model calls, which covers long runs with nobody typing.

The reading is what the latest request of the main conversation had in context: input, cache read and
cache creation tokens. The transcript is written with a delay, so the reading can be slightly low.

It always exits 0, because a crash here must not cost the user a message.
"""
import json
import os
import sys
import tempfile
import time

REMIND_PCT = 85.0
AUDIT_PCT = 90.0
RE_ASK_GROWTH_PCT = 3.0

MARKER_PREFIX = "claude-context-audit-"

ESCAPES = ("/my-compact", "/compact", "/clear", "/context", "/resume", "/exit", "/quit")
OVERRIDE = "!force"

WINDOW = 1_000_000


def context_limit(data):
    """CLAUDE_CONTEXT_LIMIT if set, else the size Claude Code reports, else 1M."""
    env = os.environ.get("CLAUDE_CONTEXT_LIMIT")
    if env and env.isdigit() and int(env) > 0:
        return int(env)

    reported = (data.get("context_window") or {}).get("context_window_size")

    return reported if isinstance(reported, int) and reported > 0 else WINDOW


def context_used(path):
    used = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                row = json.loads(line)
            except Exception:
                continue
            # Rows that mark a compaction carry no usage. Without this reset, the reading from before
            # it would still count.
            if row.get("subtype") == "compact_boundary" or row.get("isCompactSummary"):
                used = 0
                continue
            if row.get("isSidechain"):
                continue
            usage = (row.get("message") or {}).get("usage")
            if not usage:
                continue
            used = (
                usage.get("input_tokens", 0)
                + usage.get("cache_read_input_tokens", 0)
                + usage.get("cache_creation_input_tokens", 0)
            )

    return used


def audit_marker(session_id):
    safe = "".join(c for c in (session_id or "nosession") if c.isalnum() or c in "-_")
    return os.path.join(tempfile.gettempdir(), MARKER_PREFIX + (safe or "nosession"))


def sweep_old_markers(keep_days=7):
    cutoff = time.time() - keep_days * 86400
    try:
        tmp = tempfile.gettempdir()
        for name in os.listdir(tmp):
            if not name.startswith(MARKER_PREFIX):
                continue
            stale = os.path.join(tmp, name)
            try:
                if os.path.getmtime(stale) < cutoff:
                    os.unlink(stale)
            except OSError:
                pass
    except OSError:
        pass


def claim_audit(marker, used, limit):
    """Whether to ask for the audit now: once per crossing, recorded in a marker file.

    O_EXCL makes the claim atomic, since PostToolBatch can fire several times at once. The question
    is repeated when usage has grown by RE_ASK_GROWTH_PCT since then, because Claude Code drops a
    PostToolBatch result when the turn ends on it.
    """
    try:
        fd = os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        try:
            with open(marker) as f:
                marked = int((f.read() or "0").strip() or 0)
        except (OSError, ValueError):
            marked = used
        if used - marked <= limit * RE_ASK_GROWTH_PCT / 100:
            return False
        try:
            with open(marker, "w") as f:
                f.write(str(used))
        except OSError:
            pass
        return True
    except OSError:
        return True
    with os.fdopen(fd, "w") as f:
        f.write(str(used))

    return True


def emit(event, text):
    payload = json.dumps({
        "hookSpecificOutput": {
            "hookEventName": event,
            "additionalContext": text,
        }
    })
    try:
        print(payload)
        sys.stdout.flush()
    except (BrokenPipeError, OSError):
        pass
    # If the reader is gone, Python would fail again while closing stdout and exit with 120
    try:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except OSError:
        pass

    sys.exit(0)


def main():
    data = json.loads(sys.stdin.buffer.read() or b"{}")

    # A subagent's tool batches arrive with the main conversation's transcript and session id
    if data.get("agent_id"):
        sys.exit(0)

    # Claude Code discards the result when the event name in it is wrong, so never guess one
    event = data.get("hook_event_name")
    if not isinstance(event, str) or not event:
        sys.exit(0)
    prompt = data.get("prompt") or ""

    head = prompt.strip().split(maxsplit=1)[0].lower() if prompt.strip() else ""
    if head in ESCAPES or OVERRIDE in prompt.lower():
        sys.exit(0)

    path = data.get("transcript_path")
    if not path or not os.path.exists(path):
        sys.exit(0)

    used = context_used(path)
    if used <= 0:
        sys.exit(0)

    limit = context_limit(data)
    pct = used / limit * 100
    marker = audit_marker(data.get("session_id"))

    if pct < AUDIT_PCT:
        try:
            os.unlink(marker)
        except OSError:
            pass

    if pct < REMIND_PCT:
        sys.exit(0)

    left = max(0, limit - used)
    reading = f"{pct:.1f}% ({used:,} of {limit:,} tokens, {left:,} left)"

    if pct >= AUDIT_PCT and claim_audit(marker, used, limit):
        sweep_old_markers()

        emit(event, (
            f"Context window reading for this turn: {reading}. That is at or past the "
            f"{AUDIT_PCT:.0f}% mark. The user installed this hook so that Claude runs the "
            "/my-compact skill now, without waiting to be asked: find what exists only in this "
            "conversation, write it to disk, then report and hand over. Compaction itself is not "
            "Claude's to do and is not reachable from here: the app compacts on its own past its "
            "own threshold, or the user types /compact."
        ))

    if event != "UserPromptSubmit":
        sys.exit(0)

    emit(event, (
        f"Context window reading for this turn: {reading}. The threshold for mentioning it "
        f"is {REMIND_PCT:.0f}%, Claude runs /my-compact on its own at {AUDIT_PCT:.0f}%, and "
        "the app compacts by itself past its own threshold. The user wants every reply in this "
        "range to open with the percentage."
    ))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)
