"""Provider adapters and history handling (no network)."""

import uuid

from sqlalchemy import text

from app.ai.anthropic_provider import to_anthropic_messages
from app.ai.openai_compat import _ThinkFilter, to_openai_messages
from app.ai.tools.catalog import TOOLS, tool_specs
from app.ai.types import ChatMessage, ToolCall, ToolResult
from app.db.session import session_scope
from app.services.conversations import INTERRUPTED, normalize_history, purge_expired_conversations
from tests.conftest import signup

CALL = ToolCall("tu_1", "search_tasks", {"query": "rent"})
HISTORY = [
    ChatMessage("user", text="find rent", context="<context>Now</context>"),
    ChatMessage(
        "assistant",
        text="Looking.",
        tool_calls=[CALL],
        provider_state={
            "provider": "anthropic",
            "content": [
                {"type": "thinking", "thinking": "", "signature": "sig"},
                {"type": "text", "text": "Looking."},
                {
                    "type": "tool_use",
                    "id": "tu_1",
                    "name": "search_tasks",
                    "input": {"query": "rent"},
                },
            ],
        },
    ),
    ChatMessage("tool", tool_results=[ToolResult("tu_1", '{"total": 0}')]),
    ChatMessage("assistant", text="None found."),
    ChatMessage("event", text="The user approved X."),
    ChatMessage("user", text="ok"),
]


def test_anthropic_replays_raw_content_and_merges_user_turns():
    out = to_anthropic_messages(HISTORY)
    assert [m["role"] for m in out] == ["user", "assistant", "user", "assistant", "user"]
    assert out[0]["content"][0]["text"] == "<context>Now</context>"
    # Raw provider content (incl. the thinking block + signature) is replayed verbatim.
    assert out[1]["content"][0] == {"type": "thinking", "thinking": "", "signature": "sig"}
    assert out[2]["content"][0]["type"] == "tool_result"
    # The app event and the next user message merge into one user turn.
    assert out[4]["content"][0]["text"] == "[App event] The user approved X."
    assert out[4]["content"][1]["text"] == "ok"


def test_anthropic_rebuilds_foreign_turns_without_provider_state():
    msgs = [ChatMessage("user", text="hi"), ChatMessage("assistant", text="", tool_calls=[CALL])]
    out = to_anthropic_messages(msgs)
    assert out[1]["content"] == [
        {"type": "tool_use", "id": "tu_1", "name": "search_tasks", "input": {"query": "rent"}}
    ]


def test_openai_messages():
    out = to_openai_messages("SYS", HISTORY)
    assert out[0] == {"role": "system", "content": "SYS"}
    assert out[1]["content"].startswith("<context>Now</context>\n\nfind rent")
    assert out[2]["tool_calls"][0]["function"] == {
        "name": "search_tasks",
        "arguments": '{"query": "rent"}',
    }
    assert out[3] == {"role": "tool", "tool_call_id": "tu_1", "content": '{"total": 0}'}
    assert out[5]["content"] == "[App event] The user approved X."


def test_think_filter_hides_reasoning_across_chunks():
    f = _ThinkFilter()
    chunks = ["<thi", "nk>secret plan</th", "ink>Hello", " there <", "b>"]
    shown = "".join(f.feed(c) for c in chunks) + f.flush()
    assert shown == "Hello there <b>"


def test_normalize_history_answers_interrupted_tool_calls():
    msgs = [ChatMessage("user", text="x"), ChatMessage("assistant", tool_calls=[CALL])]
    fixed = normalize_history(msgs)
    assert fixed[-1].role == "tool"
    assert fixed[-1].tool_results[0].content == INTERRUPTED
    assert fixed[-1].tool_results[0].is_error
    # Complete histories are untouched.
    assert normalize_history(HISTORY) == HISTORY


def test_tool_specs_are_stable_and_self_contained():
    specs = tool_specs()
    assert [s.name for s in specs] == sorted(t.name for t in TOOLS)
    for s in specs:
        assert "$defs" not in str(s.input_schema) and "$ref" not in str(s.input_schema)
        assert s.input_schema["type"] == "object"
    plan = next(s for s in specs if s.name == "propose_schedule")
    block = plan.input_schema["properties"]["blocks"]["items"]
    assert "title" in block["properties"] and block["additionalProperties"] is False


async def test_retention_purges_only_expired(client):
    await signup(client)
    async with session_scope(system=True) as db:
        uid = (await db.execute(text("SELECT id FROM users"))).scalar_one()
        old, fresh = uuid.uuid4(), uuid.uuid4()
        for cid, age in ((old, 100), (fresh, 5)):
            await db.execute(
                text(
                    "INSERT INTO conversations (id, user_id, title, last_message_at, created_at,"
                    " updated_at) VALUES (:id, :u, 't', now() - make_interval(days => :d),"
                    " now(), now())"
                ),
                {"id": cid, "u": uid, "d": age},
            )
    async with session_scope(system=True) as db:
        assert await purge_expired_conversations(db) == 1
        left = (await db.execute(text("SELECT id FROM conversations"))).scalars().all()
    assert left == [fresh]
