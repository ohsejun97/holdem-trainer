"""핸드 기록 저장소. 모든 패와 덱까지 읽을 수 있으므로 저장과 재생에만 쓴다.

힌트와 복기 평가는 이 모듈이 아니라 coach_reader를 써야 한다.
"""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Self

from holdem import __version__
from holdem.core.cards import format_cards, parse_cards
from holdem.core.positions import position_of
from holdem.session.game import SessionConfig
from holdem.session.records import (
    BotConfig,
    DecisionRecord,
    HandRecord,
    PlayerRecord,
)
from holdem.storage.rows import action_from_row, panel_from_row
from holdem.storage.schema import SCHEMA, SCHEMA_VERSION


class HandStore:
    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._prepare_schema()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._db.close()

    def _prepare_schema(self) -> None:
        (version,) = self._db.execute("PRAGMA user_version").fetchone()
        if version == 0:
            self._db.executescript(
                f"BEGIN; {SCHEMA} PRAGMA user_version = {SCHEMA_VERSION}; COMMIT;"
            )
        elif version != SCHEMA_VERSION:
            raise ValueError(f"지원하지 않는 기록 파일 버전입니다: {version}")

    # --- 저장 ---

    def begin_session(
        self, seed: int, config: SessionConfig, *, mode: str = "play"
    ) -> "SessionRecorder":
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO sessions (started_at, mode, seed, small_blind, big_blind,"
                " starting_stack, reset_stacks, app_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    datetime.now(UTC).isoformat(timespec="seconds"),
                    mode,
                    str(seed),
                    config.small_blind,
                    config.big_blind,
                    config.starting_stack,
                    config.reset_stacks,
                    __version__,
                ),
            )
        assert cursor.lastrowid is not None
        return SessionRecorder(self, cursor.lastrowid)

    def save_hand(self, session_id: int, record: HandRecord) -> int:
        """핸드 하나를 한 번에 저장한다. 중간에 실패하면 아무것도 남지 않는다."""
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO hands (session_id, number, button, deck_seed, deck, board)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    session_id,
                    record.number,
                    record.button,
                    str(record.deck_seed),
                    format_cards(record.deck),
                    format_cards(record.board),
                ),
            )
            hand_id = cursor.lastrowid
            assert hand_id is not None
            count = len(record.players)
            self._db.executemany(
                "INSERT INTO hand_players VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        hand_id,
                        p.seat,
                        position_of(p.seat, record.button, count).value,
                        self._bot_config_id(p.bot) if p.bot else None,
                        p.starting_stack,
                        p.rebuy,
                        format_cards(p.hole_cards),
                        p.net,
                    )
                    for p in record.players
                ],
            )
            self._db.executemany(
                "INSERT INTO actions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        hand_id,
                        step,
                        d.action.seat,
                        int(d.action.street),
                        d.action.type.value,
                        d.action.paid,
                        d.action.street_bet,
                        d.action.is_all_in,
                        d.action.pot_before,
                        d.action.to_call_before,
                        d.is_tilted,
                    )
                    for step, d in enumerate(record.decisions)
                ],
            )
            self._db.executemany(
                "INSERT INTO panel_snapshots VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        hand_id,
                        step,
                        d.panel.was_visible,
                        d.panel.values.opponents,
                        d.panel.values.random_equity,
                        d.panel.values.range_equity,
                        d.panel.values.required_equity,
                        json.dumps(d.panel.values.category_probabilities),
                    )
                    for step, d in enumerate(record.decisions)
                    if d.panel
                ],
            )
        return hand_id

    def _bot_config_id(self, bot: BotConfig) -> int:
        key = (bot.name, bot.version, json.dumps(dict(bot.parameters), sort_keys=True))
        self._db.execute(
            "INSERT OR IGNORE INTO bot_configs (name, version, parameters) VALUES (?, ?, ?)", key
        )
        row = self._db.execute(
            "SELECT id FROM bot_configs WHERE name = ? AND version = ? AND parameters = ?", key
        ).fetchone()
        return int(row[0])

    # --- 읽기 ---

    def hand_ids(self, session_id: int | None = None) -> list[int]:
        where, values = ("", ()) if session_id is None else ("WHERE session_id = ?", (session_id,))
        rows = self._db.execute(f"SELECT id FROM hands {where} ORDER BY id", values)
        return [row[0] for row in rows]

    def load_hand(self, hand_id: int) -> HandRecord:
        hand = self._db.execute(
            "SELECT number, button, small_blind, big_blind, deck_seed, deck, board"
            " FROM hands JOIN sessions ON sessions.id = session_id WHERE hands.id = ?",
            (hand_id,),
        ).fetchone()
        if hand is None:
            raise KeyError(f"없는 핸드입니다: {hand_id}")
        number, button, small_blind, big_blind, deck_seed, deck, board = hand
        players = self._db.execute(
            "SELECT seat, name, version, parameters, starting_stack, rebuy, hole_cards, net"
            " FROM hand_players LEFT JOIN bot_configs ON bot_configs.id = bot_config_id"
            " WHERE hand_id = ? ORDER BY seat",
            (hand_id,),
        )
        steps = self._db.execute(
            "SELECT seat, street, type, paid, street_bet, is_all_in, pot_before, to_call_before,"
            " is_tilted, was_visible, opponents, random_equity, range_equity, required_equity,"
            " categories FROM actions LEFT JOIN panel_snapshots USING (hand_id, step)"
            " WHERE hand_id = ? ORDER BY step",
            (hand_id,),
        )
        return HandRecord(
            number=number,
            button=button,
            small_blind=small_blind,
            big_blind=big_blind,
            deck_seed=int(deck_seed),
            deck=parse_cards(deck),
            board=parse_cards(board),
            players=tuple(
                PlayerRecord(
                    seat=seat,
                    bot=BotConfig(name, version, json.loads(parameters)) if name else None,
                    starting_stack=starting_stack,
                    rebuy=rebuy,
                    hole_cards=parse_cards(hole_cards),
                    net=net,
                )
                for seat, name, version, parameters, starting_stack, rebuy, hole_cards, net in (
                    players
                )
            ),
            decisions=tuple(
                DecisionRecord(action_from_row(row[:8]), bool(row[8]), panel_from_row(row[9:]))
                for row in steps
            ),
        )


class SessionRecorder:
    """GameSession에 넘기는 기록기."""

    def __init__(self, store: HandStore, session_id: int) -> None:
        self.session_id = session_id
        self._store = store

    def save_hand(self, record: HandRecord) -> None:
        self._store.save_hand(self.session_id, record)
