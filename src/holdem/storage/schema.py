"""기록 DB의 구조. exe에 따로 파일을 넣지 않아도 되게 파이썬 문자열로 둔다."""

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE sessions (
    id             INTEGER PRIMARY KEY,
    started_at     TEXT    NOT NULL,
    mode           TEXT    NOT NULL,  -- play / simulation
    seed           TEXT    NOT NULL,  -- 128비트라 INTEGER에 들어가지 않는다
    small_blind    INTEGER NOT NULL,
    big_blind      INTEGER NOT NULL,
    starting_stack INTEGER NOT NULL,
    reset_stacks   INTEGER NOT NULL,
    app_version    TEXT    NOT NULL
);

-- 같은 설정은 한 번만 저장한다. 난이도를 조절하면 새 줄이 생기고 핸드마다 연결된다.
CREATE TABLE bot_configs (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    version    TEXT NOT NULL,
    parameters TEXT NOT NULL,  -- JSON
    UNIQUE (name, version, parameters)
);

CREATE TABLE hands (
    id         INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions (id),
    number     INTEGER NOT NULL,
    button     INTEGER NOT NULL,
    deck_seed  TEXT    NOT NULL,
    deck       TEXT    NOT NULL,
    board      TEXT    NOT NULL,
    UNIQUE (session_id, number)
);

CREATE TABLE hand_players (
    hand_id        INTEGER NOT NULL REFERENCES hands (id),
    seat           INTEGER NOT NULL,
    position       TEXT    NOT NULL,
    bot_config_id  INTEGER REFERENCES bot_configs (id),  -- NULL이면 사람
    starting_stack INTEGER NOT NULL,
    rebuy          INTEGER NOT NULL,
    hole_cards     TEXT    NOT NULL,
    net            INTEGER NOT NULL,
    PRIMARY KEY (hand_id, seat)
) WITHOUT ROWID;

CREATE TABLE actions (
    hand_id        INTEGER NOT NULL REFERENCES hands (id),
    step           INTEGER NOT NULL,
    seat           INTEGER NOT NULL,
    street         INTEGER NOT NULL,
    type           TEXT    NOT NULL,
    paid           INTEGER NOT NULL,
    street_bet     INTEGER NOT NULL,
    is_all_in      INTEGER NOT NULL,
    pot_before     INTEGER NOT NULL,
    to_call_before INTEGER NOT NULL,
    is_tilted      INTEGER NOT NULL,
    PRIMARY KEY (hand_id, step)
) WITHOUT ROWID;

CREATE TABLE panel_snapshots (
    hand_id         INTEGER NOT NULL,
    step            INTEGER NOT NULL,
    was_visible     INTEGER NOT NULL,
    opponents       INTEGER NOT NULL,
    random_equity   REAL    NOT NULL,
    range_equity    REAL    NOT NULL,
    required_equity REAL,
    categories      TEXT    NOT NULL,  -- JSON
    PRIMARY KEY (hand_id, step),
    FOREIGN KEY (hand_id, step) REFERENCES actions (hand_id, step)
) WITHOUT ROWID;

-- 복기와 힌트 평가는 이 뷰로만 패를 읽는다. 사람의 패만 나온다.
CREATE VIEW my_hole_cards AS
SELECT hand_id, seat, hole_cards FROM hand_players WHERE bot_config_id IS NULL;
"""
