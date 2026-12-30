"""SQLite 저장, 재생, 복기용 조회의 정보 차단."""

import sqlite3
from collections.abc import Iterator
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest

from holdem import cli
from holdem.bots.profiles import BotKind, create_bot
from holdem.core.actions import Action, ActionTaken
from holdem.core.cards import Card, format_cards
from holdem.engine.events import HandEnded
from holdem.session.game import GameSession
from holdem.session.records import HandRecord
from holdem.storage.coach_reader import CoachReader, PastDecision
from holdem.storage.database import HandStore
from holdem.storage.replay import ReplayMismatchError, replay
from holdem.view.player_view import PlayerView
from tests.helpers import events_of
from tests.test_game_session import HUMAN, MemoryRecorder, human_action
from tests.test_player_view import leaves

HANDS = 40


class Played:
    """사람이 낀 세션을 DB에 저장하고, 사람이 실제로 본 화면도 따로 모아 둔다."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.memory = MemoryRecorder()
        self.seen: list[tuple[PlayerView, Action]] = []
        with HandStore(path) as store:
            session = GameSession([None, *(create_bot(k) for k in BotKind)], 2**127 + 5)
            self.session_id = store.begin_session(2**127 + 5, session.config).session_id
            session = GameSession(
                [None, *(create_bot(k) for k in BotKind)], 2**127 + 5, recorder=self.memory
            )
            rng = np.random.default_rng(4)
            for _ in range(HANDS):
                session.start_hand()
                while session.current_actor is not None:
                    if session.is_human_turn:
                        view = session.human_view()
                        action = human_action(view, rng)
                        self.seen.append((view, action))
                        session.submit(action)
                    else:
                        session.play_bot()
                store.save_hand(self.session_id, self.memory.records[-1])


@pytest.fixture(scope="module")
def played(tmp_path_factory: pytest.TempPathFactory) -> Played:
    return Played(tmp_path_factory.mktemp("db") / "hands.db")


@pytest.fixture
def store(played: Played) -> Iterator[HandStore]:
    with HandStore(played.path) as opened:
        yield opened


@pytest.fixture
def coach(played: Played) -> Iterator[CoachReader]:
    with CoachReader(played.path) as opened:
        yield opened


# --- 저장과 재생 ---


def test_saved_hand_loads_back_exactly(played: Played, store: HandStore) -> None:
    ids = store.hand_ids(played.session_id)
    assert [store.load_hand(hand_id) for hand_id in ids] == played.memory.records


def test_every_saved_hand_replays_to_the_same_result(store: HandStore) -> None:
    for hand_id in store.hand_ids():
        record = store.load_hand(hand_id)
        hand = replay(record)
        assert events_of(hand.events, ActionTaken) == [d.action for d in record.decisions]
        assert events_of(hand.events, HandEnded)[0].net == tuple(p.net for p in record.players)


def test_replay_does_not_need_the_original_bots(store: HandStore) -> None:
    record = store.load_hand(1)
    players = tuple(
        replace(p, bot=replace(p.bot, name="사라진 봇", version="old") if p.bot else None)
        for p in record.players
    )
    assert replay(replace(record, players=players)).is_complete


def test_replay_detects_a_damaged_record(store: HandStore) -> None:
    record = store.load_hand(1)
    first = record.players[0]
    broken: list[HandRecord] = [
        replace(record, players=(replace(first, net=first.net + 1), *record.players[1:])),
        replace(record, deck=(record.deck[1], record.deck[0], *record.deck[2:])),
    ]
    for damaged in broken:
        with pytest.raises(ReplayMismatchError):
            replay(damaged)


def test_bot_settings_and_session_seed_are_saved(played: Played, store: HandStore) -> None:
    db = sqlite3.connect(played.path)
    assert db.execute("SELECT seed FROM sessions").fetchone() == (str(2**127 + 5),)
    assert db.execute("SELECT count(*) FROM bot_configs").fetchone() == (4,)
    bots = {p.bot.name: p.bot for p in store.load_hand(1).players if p.bot}
    for kind in BotKind:
        original = create_bot(kind)
        assert bots[kind.value].version == original.version
        assert bots[kind.value].parameters == original.parameters
    db.close()


def test_changed_parameters_become_a_new_config(tmp_path: Path) -> None:
    memory = MemoryRecorder()
    with HandStore(tmp_path / "a.db") as store:
        for tilt in (True, False):
            session = GameSession([create_bot(k, tilt=tilt) for k in BotKind], 1, recorder=memory)
            recorder = store.begin_session(1, session.config)
            session.start_hand()
            while session.current_actor is not None:
                session.play_bot()
            recorder.save_hand(memory.records[-1])
        first, second = (store.load_hand(i) for i in store.hand_ids())
    assert first.players[0].bot != second.players[0].bot


def test_failed_save_leaves_nothing_behind(tmp_path: Path, played: Played) -> None:
    record = played.memory.records[0]
    broken = replace(record, decisions=(*record.decisions, None))  # type: ignore[arg-type]
    with HandStore(tmp_path / "b.db") as store:
        session_id = store.begin_session(1, GameSession([None], 1).config).session_id
        with pytest.raises(AttributeError):
            store.save_hand(session_id, broken)
        assert store.hand_ids() == []


def test_existing_file_can_be_opened_again(played: Played) -> None:
    for _ in range(2):
        with HandStore(played.path) as store:
            assert len(store.hand_ids()) == HANDS


def test_unknown_file_version_is_rejected(tmp_path: Path) -> None:
    db = sqlite3.connect(tmp_path / "c.db")
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(ValueError):
        HandStore(tmp_path / "c.db")


# --- 복기용 조회 ---


def all_past_decisions(coach: CoachReader) -> list[PastDecision]:
    return [d for hand_id in coach.my_hand_ids() for d in coach.my_decisions(hand_id)]


def test_coach_sees_exactly_what_i_saw(played: Played, coach: CoachReader) -> None:
    past = all_past_decisions(coach)
    assert [(d.view, d.action.to_action()) for d in past] == played.seen
    recorded = [d.panel for r in played.memory.records for d in r.decisions if d.panel]
    assert [d.panel for d in past] == recorded


def test_coach_results_contain_no_opponent_cards(played: Played, coach: CoachReader) -> None:
    for decision in all_past_decisions(coach):
        mine = played.memory.records[decision.hand_id - 1].players[HUMAN].hole_cards
        cards = {value for value in leaves(decision.view) if isinstance(value, Card)}
        assert cards == {*mine, *decision.view.board}
    assert not {f.name for f in fields(PastDecision)} & {"net", "result", "deck", "seed"}


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT hole_cards FROM hand_players",
        "SELECT * FROM hand_players",
        "SELECT seat FROM hand_players WHERE hole_cards LIKE 'A%'",
        "SELECT max(hole_cards) FROM hand_players",
        "SELECT h.hole_cards FROM my_hole_cards m JOIN hand_players h USING (hand_id)",
        "SELECT deck FROM hands",
        "SELECT deck_seed FROM hands",
        "SELECT seed FROM sessions",
        "SELECT net FROM hand_players",
        "SELECT is_tilted FROM actions",
        "SELECT parameters FROM bot_configs",
        "SELECT sql FROM sqlite_master",
        "DELETE FROM actions",
        "UPDATE hands SET board = ''",
        "CREATE TEMP VIEW my_hole_cards AS SELECT hand_id, seat, hole_cards FROM hand_players",
        "ATTACH DATABASE ':memory:' AS other",
        "PRAGMA writable_schema = 1",
    ],
)
def test_coach_connection_refuses_secret_columns_and_writes(coach: CoachReader, sql: str) -> None:
    """조회 함수뿐 아니라 연결 자체가 막혀 있어, 어떤 SQL을 써도 남의 패를 읽을 수 없다."""
    with pytest.raises(sqlite3.DatabaseError, match=r"prohibited|not authorized"):
        coach._db.execute(sql)


def test_changing_opponent_cards_in_the_database_changes_nothing_for_the_coach(
    played: Played, tmp_path: Path
) -> None:
    copy = tmp_path / "copy.db"
    source, target = sqlite3.connect(played.path), sqlite3.connect(copy)
    source.backup(target)
    fake = format_cards([Card(0), Card(1)])
    target.execute(
        "UPDATE hand_players SET hole_cards = ? WHERE bot_config_id IS NOT NULL", (fake,)
    )
    target.execute("UPDATE hands SET deck = '', deck_seed = '0'")
    target.commit()
    source.close()
    target.close()
    with CoachReader(played.path) as original, CoachReader(copy) as changed:
        assert all_past_decisions(original) == all_past_decisions(changed)


def test_coach_rejects_hands_i_did_not_play(coach: CoachReader) -> None:
    with pytest.raises(KeyError):
        list(coach.my_decisions(9999))


def test_coach_needs_an_existing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        CoachReader(tmp_path / "none.db")


# --- 명령줄 ---


def test_cli_simulates_verifies_and_replays(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = ["--db", str(tmp_path / "sim.db")]
    assert cli.main(["simulate", "--hands", "30", "--seed", "1", *db]) == 0
    assert "손익 합계: 0" in capsys.readouterr().out
    assert cli.main(["verify", *db]) == 0
    assert "30핸드 재생 결과가 모두 기록과 같습니다" in capsys.readouterr().out
    assert cli.main(["replay", "--hand", "1", "--show-all", *db]) == 0
    assert capsys.readouterr().out.count("의 패:") == 5


def test_cli_replay_hides_cards_that_were_not_shown(
    played: Played, store: HandStore, capsys: pytest.CaptureFixture[str]
) -> None:
    folded_out = next(i for i in store.hand_ids() if len(store.load_hand(i).board) < 5)
    assert cli.main(["replay", "--hand", str(folded_out), "--db", str(played.path)]) == 0
    assert capsys.readouterr().out.count("의 패:") == 1  # 내 패만
