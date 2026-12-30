"""Small compatibility migrations for private-beta upgrades.

SQLAlchemy ``create_all`` creates new tables but does not alter existing tables.
This module keeps upgrades additive and idempotent for both SQLite development
and PostgreSQL/Render deployments.
"""
from sqlalchemy import inspect, text


def _add_column_if_missing(engine, table: str, column: str, ddl: str) -> bool:
    inspector = inspect(engine)
    if table not in set(inspector.get_table_names()):
        return False
    cols = {c["name"] for c in inspect(engine).get_columns(table)}
    if column in cols:
        return False
    # Identifiers and DDL strings are fixed in source; no user-controlled SQL.
    with engine.begin() as conn:
        conn.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {ddl}'))
    return True


def apply_compat_migrations(engine):
    # Earlier voice-note compatibility migrations.
    _add_column_if_missing(engine, "voice_notes", "transcribed_at", "TIMESTAMP")
    _add_column_if_missing(engine, "group_voice_notes", "transcribed_at", "TIMESTAMP")

    # V2.10.6: distinguish voice and video calls without changing old history.
    _add_column_if_missing(engine, "call_records", "call_type", "VARCHAR(12) DEFAULT 'VOICE'")

    # V2.10.5: Q Predict moves new predictions from isolated Predict Credits to
    # the authoritative V2.8 Q wallet. Existing rows are explicitly marked PC
    # so historical test positions are never converted 1:1 into Q.
    wallet_unit_added = _add_column_if_missing(
        engine, "q_predict_markets", "wallet_unit", "VARCHAR(8) DEFAULT 'PC'"
    )

    # Backend-editable Q Predict limits. These are Q micros (1 Q = 1,000,000).
    _add_column_if_missing(engine, "q_predict_config", "minimum_stake_micros", "BIGINT DEFAULT 1000000")
    _add_column_if_missing(engine, "q_predict_config", "maximum_stake_micros", "BIGINT DEFAULT 100000000")
    _add_column_if_missing(engine, "q_predict_config", "per_market_limit_micros", "BIGINT DEFAULT 250000000")
    _add_column_if_missing(engine, "q_predict_config", "daily_exposure_limit_micros", "BIGINT DEFAULT 500000000")
    _add_column_if_missing(engine, "q_predict_config", "weekly_exposure_limit_micros", "BIGINT DEFAULT 1500000000")

    # Only execute the PC -> Q mode switch on the deployment where the market
    # unit column is first introduced. Subsequent restarts respect Admin choices.
    if wallet_unit_added:
        existing = set(inspect(engine).get_table_names())
        with engine.begin() as conn:
            conn.execute(text(
                "UPDATE q_predict_markets SET wallet_unit='PC' "
                "WHERE wallet_unit IS NULL OR wallet_unit=''"
            ))
            if "q_predict_config" in existing:
                conn.execute(text(
                    "UPDATE q_predict_config SET real_q_enabled=TRUE, test_mode=FALSE"
                ))

    # V6.2.0: Q Meetings host controls, passcode, webinar locks, hand-raise & attendance tracking.
    _add_column_if_missing(engine, "connect610_meetings", "locked", "BOOLEAN DEFAULT FALSE")
    _add_column_if_missing(engine, "connect610_meetings", "passcode_hash", "VARCHAR(128) DEFAULT ''")
    _add_column_if_missing(engine, "connect610_meetings", "allow_unmute", "BOOLEAN DEFAULT TRUE")
    _add_column_if_missing(engine, "connect610_meetings", "allow_video", "BOOLEAN DEFAULT TRUE")
    _add_column_if_missing(engine, "connect610_meetings", "allow_screen_share", "BOOLEAN DEFAULT TRUE")
    _add_column_if_missing(engine, "connect610_meetings", "chat_mode", "VARCHAR(16) DEFAULT 'ALL'")
    _add_column_if_missing(engine, "connect610_meetings", "spotlight_user_id", "INTEGER")
    _add_column_if_missing(engine, "connect610_meetings", "host_max_people", "INTEGER")
    _add_column_if_missing(engine, "connect610_meetings", "host_max_minutes", "INTEGER")
    _add_column_if_missing(engine, "connect610_meetings", "ai_summary_enabled", "BOOLEAN DEFAULT FALSE")
    _add_column_if_missing(engine, "connect610_meetings", "ai_summary_text", "TEXT DEFAULT ''")
    _add_column_if_missing(engine, "connect610_members", "hand_raised", "BOOLEAN DEFAULT FALSE")
    _add_column_if_missing(engine, "connect610_members", "hand_raised_at", "TIMESTAMP")
    _add_column_if_missing(engine, "connect610_members", "can_speak", "BOOLEAN DEFAULT FALSE")
    _add_column_if_missing(engine, "connect610_members", "joined_at", "TIMESTAMP")
    _add_column_if_missing(engine, "connect610_members", "left_at", "TIMESTAMP")
    _add_column_if_missing(engine, "connect610_members", "attendance_seconds", "INTEGER DEFAULT 0")

    _create_performance_indexes(engine)


def _create_performance_indexes(engine):
    """Additive hot-path indexes. CREATE INDEX IF NOT EXISTS works on SQLite/PostgreSQL."""
    existing=set(inspect(engine).get_table_names())
    statements=[]
    if "chats" in existing:
        statements += [
            'CREATE INDEX IF NOT EXISTS ix_chats_user1_updated ON chats (user1_id, updated_at)',
            'CREATE INDEX IF NOT EXISTS ix_chats_user2_updated ON chats (user2_id, updated_at)',
        ]
    if "messages" in existing:
        statements += [
            'CREATE INDEX IF NOT EXISTS ix_messages_chat_id_id ON messages (chat_id, id)',
            'CREATE INDEX IF NOT EXISTS ix_messages_chat_sender_read ON messages (chat_id, sender_id, read_at)',
        ]
    if "message_hidden" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_message_hidden_user_msg ON message_hidden (user_id, message_id)')
    if "message_meta" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_message_meta_message_id ON message_meta (message_id)')
    if "message_attachments" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_message_attachments_message_id ON message_attachments (message_id)')
    if "message_reactions" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_message_reactions_message_id ON message_reactions (message_id)')
    if "chat_settings" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_chat_settings_user_chat ON chat_settings (user_id, chat_id)')
    if "chat_preferences" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_chat_preferences_user_chat ON chat_preferences (user_id, chat_id)')
    if "v21318_forwarded_messages" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_forwarded_messages_kind_msg ON v21318_forwarded_messages (kind, message_id)')
    if "group_messages" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_group_messages_group_id_id ON group_messages (group_id, id)')
    if "group_members" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_group_members_user_group ON group_members (user_id, group_id)')
    if "call_records" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_call_records_chat_started ON call_records (chat_id, started_at)')
    if "push_devices" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_push_devices_user_updated ON push_devices (user_id, updated_at)')
    if "q_predict_markets" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_q_predict_markets_status_close ON q_predict_markets (status, close_at)')
    if "v21310_predict_q_positions" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_v21310_q_pos_user_status ON v21310_predict_q_positions (user_id, status)')
    if "v2138_predict_demo_positions" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_v2138_demo_pos_user_status ON v2138_predict_demo_positions (user_id, status)')
    if "v318_networker_sales" in existing:
        statements.append('CREATE INDEX IF NOT EXISTS ix_v318_net_sales_referrer ON v318_networker_sales (referrer_user_id, eligible_for_rank)')
    if not statements:return
    with engine.begin() as conn:
        for sql in statements:conn.execute(text(sql))
