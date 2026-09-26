from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from vera.state import SQLiteState


NOW = "2026-04-26T10:00:00+00:00"


def test_database_state_survives_independent_repository_instances(tmp_path):
    database_path = tmp_path / "persistent.sqlite3"
    first = SQLiteState(database_path)
    first.upsert_context(
        scope="merchant",
        context_id="m_001",
        version=1,
        payload={"name": "Merchant"},
        delivered_at=NOW,
    )

    second = SQLiteState(database_path)
    stored = second.get_context("merchant", "m_001")

    assert stored is not None
    assert stored.payload == {"name": "Merchant"}


def test_database_uses_wal_and_concurrent_writes_keep_newest_version(tmp_path):
    state = SQLiteState(tmp_path / "concurrent.sqlite3")
    with state.connection() as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"

    def write(version: int):
        return state.upsert_context(
            scope="merchant",
            context_id="m_concurrent",
            version=version,
            payload={"version": version},
            delivered_at=NOW,
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(write, range(20, 0, -1)))

    stored = state.get_context("merchant", "m_concurrent")
    assert stored is not None
    assert stored.version == 20
    assert stored.payload == {"version": 20}


def test_all_required_state_tables_are_created_and_cleared(tmp_path):
    state = SQLiteState(tmp_path / "state.sqlite3")
    state.upsert_context(
        scope="trigger",
        context_id="trg_001",
        version=1,
        payload={"kind": "research_digest"},
        delivered_at=NOW,
    )
    state.create_conversation(
        conversation_id="conv_001",
        merchant_id="m_001",
        trigger_id="trg_001",
        created_at=NOW,
        fact_plan={"objective": "share research"},
    )
    state.add_turn(
        conversation_id="conv_001",
        role="merchant",
        message="Yes",
        turn_number=2,
        received_at=NOW,
    )
    state.add_suppression(
        suppression_key="research:dentists:week",
        recipient_id="m_001",
        trigger_id="trg_001",
        created_at=NOW,
    )
    state.record_body_hash("conv_001", "abc123", NOW)
    state.opt_out("m_002", NOW, "stop")
    state.defer(
        recipient_id="m_001",
        conversation_id="conv_001",
        resume_at=NOW,
        reason="auto_reply",
    )
    state.save_fact_plan(
        conversation_id="conv_001",
        trigger_id="trg_001",
        snapshot={"claims": ["fact"]},
        created_at=NOW,
    )
    state.set_runtime_value("latest_simulated_time", NOW)

    before = state.table_counts()
    assert all(before[table] > 0 for table in state.CLEARABLE_TABLES)

    state.clear_all()

    assert state.table_counts() == {
        table: 0 for table in state.CLEARABLE_TABLES
    }
