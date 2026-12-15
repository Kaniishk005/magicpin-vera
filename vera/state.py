"""SQLite persistence for contexts and future conversation policy state."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator
from datetime import datetime, timezone


@dataclass(frozen=True)
class ContextWriteResult:
    accepted: bool
    current_version: int
    stored_at: str
    replayed: bool = False


@dataclass(frozen=True)
class StoredContext:
    scope: str
    context_id: str
    version: int
    payload: dict[str, Any]
    delivered_at: str
    stored_at: str


@dataclass(frozen=True)
class StoredConversation:
    conversation_id: str
    merchant_id: str | None
    customer_id: str | None
    trigger_id: str | None
    state: str
    purpose: str | None
    fact_plan: dict[str, Any] | None
    updated_at: str


@dataclass(frozen=True)
class StoredTurn:
    conversation_id: str
    role: str
    message: str
    turn_number: int
    received_at: str
    classification: str | None
    resulting_state: str | None
    body_hash: str | None
    auto_reply_signature: str | None
    response: dict[str, Any] | None


class SQLiteState:
    """Small connection-per-operation store suitable for FastAPI threads."""

    CLEARABLE_TABLES = (
        "fact_plan_snapshots",
        "outbound_body_hashes",
        "conversation_turns",
        "suppression_records",
        "recipient_opt_outs",
        "deferred_state",
        "conversations",
        "contexts",
        "runtime_state",
    )
    EXTRA_CLEARABLE_TABLES = ("auto_reply_signatures",)

    def __init__(self, database_path: Path | str):
        self.database_path = Path(database_path).resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(
            self.database_path,
            timeout=5.0,
            isolation_level=None,
            check_same_thread=False,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS contexts (
                    scope TEXT NOT NULL,
                    context_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    delivered_at TEXT NOT NULL,
                    stored_at TEXT NOT NULL,
                    PRIMARY KEY (scope, context_id)
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    merchant_id TEXT,
                    customer_id TEXT,
                    trigger_id TEXT,
                    state TEXT NOT NULL,
                    purpose TEXT,
                    fact_plan_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversation_turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    message TEXT NOT NULL,
                    turn_number INTEGER NOT NULL,
                    received_at TEXT NOT NULL,
                    classification TEXT,
                    resulting_state TEXT,
                    body_hash TEXT,
                    auto_reply_signature TEXT,
                    response_json TEXT,
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(conversation_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS suppression_records (
                    suppression_key TEXT NOT NULL,
                    recipient_id TEXT NOT NULL,
                    trigger_id TEXT,
                    created_at TEXT NOT NULL,
                    expires_at TEXT,
                    reason TEXT,
                    PRIMARY KEY (suppression_key, recipient_id)
                );

                CREATE TABLE IF NOT EXISTS outbound_body_hashes (
                    conversation_id TEXT NOT NULL,
                    body_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (conversation_id, body_hash),
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(conversation_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS recipient_opt_outs (
                    recipient_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    reason TEXT
                );

                CREATE TABLE IF NOT EXISTS deferred_state (
                    recipient_id TEXT PRIMARY KEY,
                    conversation_id TEXT,
                    resume_at TEXT NOT NULL,
                    reason TEXT
                );

                CREATE TABLE IF NOT EXISTS auto_reply_signatures (
                    recipient_id TEXT NOT NULL,
                    signature TEXT NOT NULL,
                    count INTEGER NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    last_conversation_id TEXT,
                    PRIMARY KEY (recipient_id, signature)
                );

                CREATE TABLE IF NOT EXISTS fact_plan_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL,
                    trigger_id TEXT,
                    snapshot_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(conversation_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS runtime_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(conversation_turns)"
                ).fetchall()
            }
            for name, sql_type in (
                ("classification", "TEXT"),
                ("resulting_state", "TEXT"),
                ("body_hash", "TEXT"),
                ("auto_reply_signature", "TEXT"),
                ("response_json", "TEXT"),
            ):
                if name not in columns:
                    connection.execute(
                        f"ALTER TABLE conversation_turns ADD COLUMN {name} {sql_type}"
                    )
            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_turn_identity
                ON conversation_turns(conversation_id, role, turn_number)
                """
            )
            context_columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(contexts)"
                ).fetchall()
            }
            if "stored_at" not in context_columns:
                connection.execute(
                    "ALTER TABLE contexts ADD COLUMN stored_at TEXT"
                )
                connection.execute(
                    """
                    UPDATE contexts
                    SET stored_at = delivered_at
                    WHERE stored_at IS NULL
                    """
                )

    def upsert_context(
        self,
        *,
        scope: str,
        context_id: str,
        version: int,
        payload: dict[str, Any],
        delivered_at: str,
        stored_at: str | None = None,
    ) -> ContextWriteResult:
        payload_json = json.dumps(
            payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True
        )
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    """
                    SELECT version, stored_at FROM contexts
                    WHERE scope = ? AND context_id = ?
                    """,
                    (scope, context_id),
                ).fetchone()
                if row is not None and int(row["version"]) > version:
                    connection.rollback()
                    return ContextWriteResult(
                        accepted=False,
                        current_version=int(row["version"]),
                        stored_at=str(row["stored_at"]),
                    )
                if row is not None and int(row["version"]) == version:
                    connection.commit()
                    return ContextWriteResult(
                        accepted=True,
                        current_version=version,
                        stored_at=str(row["stored_at"]),
                        replayed=True,
                    )

                effective_stored_at = stored_at or datetime.now(timezone.utc).isoformat()
                connection.execute(
                    """
                    INSERT INTO contexts
                        (scope, context_id, version, payload_json, delivered_at, stored_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(scope, context_id) DO UPDATE SET
                        version = excluded.version,
                        payload_json = excluded.payload_json,
                        delivered_at = excluded.delivered_at,
                        stored_at = excluded.stored_at
                    """,
                    (
                        scope,
                        context_id,
                        version,
                        payload_json,
                        delivered_at,
                        effective_stored_at,
                    ),
                )
                connection.commit()
                return ContextWriteResult(
                    accepted=True,
                    current_version=version,
                    stored_at=effective_stored_at,
                )
            except Exception:
                connection.rollback()
                raise

    def get_context(self, scope: str, context_id: str) -> StoredContext | None:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT
                    scope, context_id, version, payload_json, delivered_at, stored_at
                FROM contexts
                WHERE scope = ? AND context_id = ?
                """,
                (scope, context_id),
            ).fetchone()
        if row is None:
            return None
        return StoredContext(
            scope=row["scope"],
            context_id=row["context_id"],
            version=int(row["version"]),
            payload=json.loads(row["payload_json"]),
            delivered_at=row["delivered_at"],
            stored_at=row["stored_at"],
        )

    def context_counts(self) -> dict[str, int]:
        counts = {
            "category": 0,
            "merchant": 0,
            "customer": 0,
            "trigger": 0,
        }
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT scope, COUNT(*) AS count FROM contexts GROUP BY scope"
            ).fetchall()
        for row in rows:
            if row["scope"] in counts:
                counts[row["scope"]] = int(row["count"])
        return counts

    def create_conversation(
        self,
        *,
        conversation_id: str,
        created_at: str,
        merchant_id: str | None = None,
        customer_id: str | None = None,
        trigger_id: str | None = None,
        state: str = "active",
        purpose: str | None = None,
        fact_plan: dict[str, Any] | None = None,
    ) -> None:
        fact_json = (
            json.dumps(fact_plan, ensure_ascii=False, sort_keys=True)
            if fact_plan is not None
            else None
        )
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO conversations (
                    conversation_id, merchant_id, customer_id, trigger_id,
                    state, purpose, fact_plan_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conversation_id,
                    merchant_id,
                    customer_id,
                    trigger_id,
                    state,
                    purpose,
                    fact_json,
                    created_at,
                    created_at,
                ),
            )

    def get_conversation(
        self, conversation_id: str
    ) -> StoredConversation | None:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT conversation_id, merchant_id, customer_id, trigger_id,
                       state, purpose, fact_plan_json, updated_at
                FROM conversations
                WHERE conversation_id = ?
                """,
                (conversation_id,),
            ).fetchone()
        if row is None:
            return None
        return StoredConversation(
            conversation_id=row["conversation_id"],
            merchant_id=row["merchant_id"],
            customer_id=row["customer_id"],
            trigger_id=row["trigger_id"],
            state=row["state"],
            purpose=row["purpose"],
            fact_plan=(
                json.loads(row["fact_plan_json"])
                if row["fact_plan_json"] is not None
                else None
            ),
            updated_at=row["updated_at"],
        )

    def add_turn(
        self,
        *,
        conversation_id: str,
        role: str,
        message: str,
        turn_number: int,
        received_at: str,
        classification: str | None = None,
        resulting_state: str | None = None,
        body_hash: str | None = None,
        auto_reply_signature: str | None = None,
        response: dict[str, Any] | None = None,
    ) -> None:
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    """
                    INSERT INTO conversation_turns (
                        conversation_id, role, message, turn_number, received_at,
                        classification, resulting_state, body_hash,
                        auto_reply_signature, response_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        conversation_id,
                        role,
                        message,
                        turn_number,
                        received_at,
                        classification,
                        resulting_state,
                        body_hash,
                        auto_reply_signature,
                        json.dumps(response, ensure_ascii=False, sort_keys=True)
                        if response is not None else None,
                    ),
                )
                connection.execute(
                    """
                    UPDATE conversations SET updated_at = ?
                    WHERE conversation_id = ?
                    """,
                    (received_at, conversation_id),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise

    def get_turn(
        self, conversation_id: str, role: str, turn_number: int
    ) -> StoredTurn | None:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT conversation_id, role, message, turn_number, received_at,
                       classification, resulting_state, body_hash,
                       auto_reply_signature, response_json
                FROM conversation_turns
                WHERE conversation_id = ? AND role = ? AND turn_number = ?
                """,
                (conversation_id, role, turn_number),
            ).fetchone()
        if row is None:
            return None
        return StoredTurn(
            conversation_id=row["conversation_id"],
            role=row["role"],
            message=row["message"],
            turn_number=int(row["turn_number"]),
            received_at=row["received_at"],
            classification=row["classification"],
            resulting_state=row["resulting_state"],
            body_hash=row["body_hash"],
            auto_reply_signature=row["auto_reply_signature"],
            response=json.loads(row["response_json"])
            if row["response_json"] else None,
        )

    def expected_inbound_turn(self, conversation_id: str) -> int:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT MAX(turn_number) AS last_turn
                FROM conversation_turns
                WHERE conversation_id = ? AND role IN ('merchant', 'customer')
                """,
                (conversation_id,),
            ).fetchone()
        return 2 if row is None or row["last_turn"] is None else int(row["last_turn"]) + 1

    def count_turn_classification(
        self, conversation_id: str, classification: str
    ) -> int:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) AS count FROM conversation_turns
                WHERE conversation_id = ? AND classification = ?
                """,
                (conversation_id, classification),
            ).fetchone()
        return int(row["count"])

    def body_seen_in_conversation(
        self, conversation_id: str, body_hash: str
    ) -> bool:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT 1 FROM outbound_body_hashes
                WHERE conversation_id = ? AND body_hash = ?
                LIMIT 1
                """,
                (conversation_id, body_hash),
            ).fetchone()
        return row is not None

    def increment_auto_reply_signature(
        self,
        *,
        recipient_id: str,
        conversation_id: str,
        signature: str,
        observed_at: datetime,
        window_seconds: int = 24 * 60 * 60,
    ) -> int:
        observed_iso = observed_at.isoformat()
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    """
                    SELECT count, last_seen_at FROM auto_reply_signatures
                    WHERE recipient_id = ? AND signature = ?
                    """,
                    (recipient_id, signature),
                ).fetchone()
                count = 1
                first_seen = observed_iso
                if row is not None:
                    try:
                        previous = datetime.fromisoformat(
                            row["last_seen_at"].replace("Z", "+00:00")
                        )
                        if 0 <= (observed_at - previous).total_seconds() <= window_seconds:
                            count = int(row["count"]) + 1
                            first = connection.execute(
                                """
                                SELECT first_seen_at FROM auto_reply_signatures
                                WHERE recipient_id = ? AND signature = ?
                                """,
                                (recipient_id, signature),
                            ).fetchone()
                            first_seen = first["first_seen_at"]
                    except ValueError:
                        count = int(row["count"]) + 1
                connection.execute(
                    """
                    INSERT INTO auto_reply_signatures (
                        recipient_id, signature, count, first_seen_at,
                        last_seen_at, last_conversation_id
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(recipient_id, signature) DO UPDATE SET
                        count = excluded.count,
                        first_seen_at = excluded.first_seen_at,
                        last_seen_at = excluded.last_seen_at,
                        last_conversation_id = excluded.last_conversation_id
                    """,
                    (
                        recipient_id,
                        signature,
                        count,
                        first_seen,
                        observed_iso,
                        conversation_id,
                    ),
                )
                connection.commit()
                return count
            except Exception:
                connection.rollback()
                raise

    def is_deferred(self, recipient_id: str, now: datetime) -> bool:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT resume_at FROM deferred_state WHERE recipient_id = ?",
                (recipient_id,),
            ).fetchone()
        if row is None:
            return False
        try:
            resume_at = datetime.fromisoformat(row["resume_at"].replace("Z", "+00:00"))
            return resume_at > now
        except ValueError:
            return True

    def persist_reply_exchange(
        self,
        *,
        conversation_id: str,
        inbound_role: str,
        inbound_message: str,
        turn_number: int,
        received_at: str,
        classification: str,
        resulting_state: str,
        response: dict[str, Any],
        recipient_id: str,
        outbound_role: str = "vera",
        outbound_body: str | None = None,
        outbound_body_hash: str | None = None,
        auto_reply_signature: str | None = None,
        resume_at: str | None = None,
        opt_out_reason: str | None = None,
    ) -> None:
        response_json = json.dumps(response, ensure_ascii=False, sort_keys=True)
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    """
                    INSERT INTO conversation_turns (
                        conversation_id, role, message, turn_number, received_at,
                        classification, resulting_state, body_hash,
                        auto_reply_signature, response_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                    """,
                    (
                        conversation_id,
                        inbound_role,
                        inbound_message,
                        turn_number,
                        received_at,
                        classification,
                        resulting_state,
                        auto_reply_signature,
                        response_json,
                    ),
                )
                if outbound_body is not None and outbound_body_hash is not None:
                    connection.execute(
                        """
                        INSERT INTO conversation_turns (
                            conversation_id, role, message, turn_number, received_at,
                            classification, resulting_state, body_hash,
                            auto_reply_signature, response_json
                        ) VALUES (?, ?, ?, ?, ?, 'OUTBOUND_REPLY', ?, ?, NULL, NULL)
                        """,
                        (
                            conversation_id,
                            outbound_role,
                            outbound_body,
                            turn_number,
                            received_at,
                            resulting_state,
                            outbound_body_hash,
                        ),
                    )
                    connection.execute(
                        """
                        INSERT INTO outbound_body_hashes
                            (conversation_id, body_hash, created_at)
                        VALUES (?, ?, ?)
                        """,
                        (conversation_id, outbound_body_hash, received_at),
                    )
                connection.execute(
                    """
                    UPDATE conversations
                    SET state = ?, updated_at = ?
                    WHERE conversation_id = ?
                    """,
                    (resulting_state, received_at, conversation_id),
                )
                if resume_at is not None:
                    connection.execute(
                        """
                        INSERT OR REPLACE INTO deferred_state
                            (recipient_id, conversation_id, resume_at, reason)
                        VALUES (?, ?, ?, ?)
                        """,
                        (recipient_id, conversation_id, resume_at, classification),
                    )
                else:
                    connection.execute(
                        "DELETE FROM deferred_state WHERE recipient_id = ?",
                        (recipient_id,),
                    )
                if opt_out_reason is not None:
                    connection.execute(
                        """
                        INSERT OR REPLACE INTO recipient_opt_outs
                            (recipient_id, created_at, reason)
                        VALUES (?, ?, ?)
                        """,
                        (recipient_id, received_at, opt_out_reason),
                    )
                connection.commit()
            except Exception:
                connection.rollback()
                raise

    def end_conversation(self, conversation_id: str, updated_at: str) -> None:
        with self.connection() as connection:
            connection.execute(
                "UPDATE conversations SET state = 'ended', updated_at = ? WHERE conversation_id = ?",
                (updated_at, conversation_id),
            )

    def is_opted_out(self, recipient_id: str) -> bool:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT 1 FROM recipient_opt_outs WHERE recipient_id = ?",
                (recipient_id,),
            ).fetchone()
        return row is not None

    def has_active_conversation(self, recipient_id: str) -> bool:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT 1 FROM conversations
                WHERE state IN ('active', 'open', 'waiting', 'committed')
                  AND (customer_id = ? OR (customer_id IS NULL AND merchant_id = ?))
                LIMIT 1
                """,
                (recipient_id, recipient_id),
            ).fetchone()
        return row is not None

    def has_recent_purpose(
        self,
        recipient_id: str,
        purpose: str,
        now: datetime,
        cooldown_seconds: int = 7 * 24 * 60 * 60,
    ) -> bool:
        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT created_at FROM conversations
                WHERE purpose = ?
                  AND (customer_id = ? OR (customer_id IS NULL AND merchant_id = ?))
                """,
                (purpose, recipient_id, recipient_id),
            ).fetchall()
        for row in rows:
            try:
                created = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
                if 0 <= (now - created).total_seconds() < cooldown_seconds:
                    return True
            except ValueError:
                return True
        return False

    def is_suppressed(
        self, suppression_key: str, recipient_id: str, now: datetime
    ) -> bool:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT expires_at FROM suppression_records
                WHERE suppression_key = ? AND recipient_id = ?
                """,
                (suppression_key, recipient_id),
            ).fetchone()
        if row is None or row["expires_at"] is None:
            return row is not None
        try:
            expiry = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
            return expiry > now
        except ValueError:
            return True

    def body_seen_for_recipient(self, recipient_id: str, body_hash: str) -> bool:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT 1 FROM outbound_body_hashes h
                JOIN conversations c ON c.conversation_id = h.conversation_id
                WHERE h.body_hash = ?
                  AND (c.customer_id = ? OR (c.customer_id IS NULL AND c.merchant_id = ?))
                LIMIT 1
                """,
                (body_hash, recipient_id, recipient_id),
            ).fetchone()
        return row is not None

    def persist_validated_action(
        self,
        *,
        conversation_id: str,
        merchant_id: str,
        customer_id: str | None,
        trigger_id: str,
        purpose: str,
        fact_plan: dict[str, Any],
        body: str,
        outbound_role: str,
        body_hash: str,
        suppression_key: str,
        recipient_id: str,
        created_at: str,
        expires_at: str | None,
    ) -> bool:
        """Commit all outbound side effects together after validation succeeds."""
        fact_json = json.dumps(fact_plan, ensure_ascii=False, sort_keys=True)
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                active = connection.execute(
                    """
                    SELECT 1 FROM conversations
                    WHERE state IN ('active', 'open', 'waiting', 'committed')
                      AND (customer_id = ? OR (customer_id IS NULL AND merchant_id = ?))
                    LIMIT 1
                    """,
                    (recipient_id, recipient_id),
                ).fetchone()
                if active is not None:
                    connection.rollback()
                    return False
                purpose_rows = connection.execute(
                    """
                    SELECT created_at FROM conversations
                    WHERE purpose = ?
                      AND (customer_id = ? OR (customer_id IS NULL AND merchant_id = ?))
                    """,
                    (purpose, recipient_id, recipient_id),
                ).fetchall()
                created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                for purpose_row in purpose_rows:
                    try:
                        previous = datetime.fromisoformat(purpose_row["created_at"].replace("Z", "+00:00"))
                        if 0 <= (created - previous).total_seconds() < 7 * 24 * 60 * 60:
                            connection.rollback()
                            return False
                    except ValueError:
                        connection.rollback()
                        return False
                existing = connection.execute(
                    """
                    SELECT expires_at FROM suppression_records
                    WHERE suppression_key = ? AND recipient_id = ?
                    """,
                    (suppression_key, recipient_id),
                ).fetchone()
                if existing is not None:
                    existing_expiry = existing["expires_at"]
                    if existing_expiry is None:
                        connection.rollback()
                        return False
                    try:
                        old_expiry = datetime.fromisoformat(existing_expiry.replace("Z", "+00:00"))
                        if old_expiry > created:
                            connection.rollback()
                            return False
                    except ValueError:
                        connection.rollback()
                        return False
                duplicate = connection.execute(
                    """
                    SELECT 1 FROM outbound_body_hashes h
                    JOIN conversations c ON c.conversation_id = h.conversation_id
                    WHERE h.body_hash = ?
                      AND (c.customer_id = ? OR (c.customer_id IS NULL AND c.merchant_id = ?))
                    LIMIT 1
                    """,
                    (body_hash, recipient_id, recipient_id),
                ).fetchone()
                if duplicate is not None:
                    connection.rollback()
                    return False
                connection.execute(
                    """
                    INSERT INTO conversations (
                        conversation_id, merchant_id, customer_id, trigger_id,
                        state, purpose, fact_plan_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?)
                    """,
                    (conversation_id, merchant_id, customer_id, trigger_id, purpose, fact_json, created_at, created_at),
                )
                connection.execute(
                    """
                    INSERT INTO conversation_turns (
                        conversation_id, role, message, turn_number, received_at,
                        classification, resulting_state, body_hash,
                        auto_reply_signature, response_json
                    ) VALUES (?, ?, ?, 1, ?, 'PROACTIVE', 'active', ?, NULL, NULL)
                    """,
                    (
                        conversation_id,
                        outbound_role,
                        body,
                        created_at,
                        body_hash,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO fact_plan_snapshots
                        (conversation_id, trigger_id, snapshot_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (conversation_id, trigger_id, fact_json, created_at),
                )
                connection.execute(
                    """
                    INSERT OR REPLACE INTO suppression_records (
                        suppression_key, recipient_id, trigger_id,
                        created_at, expires_at, reason
                    ) VALUES (?, ?, ?, ?, ?, 'validated proactive send')
                    """,
                    (suppression_key, recipient_id, trigger_id, created_at, expires_at),
                )
                connection.execute(
                    """
                    INSERT INTO outbound_body_hashes
                        (conversation_id, body_hash, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (conversation_id, body_hash, created_at),
                )
                connection.commit()
                return True
            except Exception:
                connection.rollback()
                raise

    def add_suppression(
        self,
        *,
        suppression_key: str,
        recipient_id: str,
        created_at: str,
        trigger_id: str | None = None,
        expires_at: str | None = None,
        reason: str | None = None,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO suppression_records (
                    suppression_key, recipient_id, trigger_id,
                    created_at, expires_at, reason
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    suppression_key,
                    recipient_id,
                    trigger_id,
                    created_at,
                    expires_at,
                    reason,
                ),
            )

    def record_body_hash(
        self, conversation_id: str, body_hash: str, created_at: str
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO outbound_body_hashes
                    (conversation_id, body_hash, created_at)
                VALUES (?, ?, ?)
                """,
                (conversation_id, body_hash, created_at),
            )

    def opt_out(
        self, recipient_id: str, created_at: str, reason: str | None = None
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO recipient_opt_outs
                    (recipient_id, created_at, reason)
                VALUES (?, ?, ?)
                """,
                (recipient_id, created_at, reason),
            )

    def defer(
        self,
        *,
        recipient_id: str,
        conversation_id: str | None,
        resume_at: str,
        reason: str | None = None,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO deferred_state
                    (recipient_id, conversation_id, resume_at, reason)
                VALUES (?, ?, ?, ?)
                """,
                (recipient_id, conversation_id, resume_at, reason),
            )

    def save_fact_plan(
        self,
        *,
        conversation_id: str,
        snapshot: dict[str, Any],
        created_at: str,
        trigger_id: str | None = None,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO fact_plan_snapshots (
                    conversation_id, trigger_id, snapshot_json, created_at
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    conversation_id,
                    trigger_id,
                    json.dumps(snapshot, ensure_ascii=False, sort_keys=True),
                    created_at,
                ),
            )

    def get_runtime_value(self, key: str) -> str | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT value FROM runtime_state WHERE key = ?", (key,)
            ).fetchone()
        return row["value"] if row is not None else None

    def set_runtime_value(self, key: str, value: str) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO runtime_state (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def table_counts(self) -> dict[str, int]:
        with self.connection() as connection:
            return {
                table: int(
                    connection.execute(
                        f"SELECT COUNT(*) FROM {table}"
                    ).fetchone()[0]
                )
                for table in self.CLEARABLE_TABLES
            }

    def clear_all(self) -> dict[str, int]:
        before = self.table_counts()
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                for table in (*self.EXTRA_CLEARABLE_TABLES, *self.CLEARABLE_TABLES):
                    connection.execute(f"DELETE FROM {table}")
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return before
