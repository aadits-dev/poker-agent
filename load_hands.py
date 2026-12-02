"""Load the two data sources into one SQLite database.

Usage: python load_hands.py [handhq_dir] [wsop_dir] [db_path]

Tables
  hands(hand_id, source, n_players, sb, bb, year, month, day)             HandHQ hands
  hand_players(hand_id, idx, player)            idx is 1..n, matching p1..pn in actions
  actions(hand_id, seq, street, player, kind, amount, voluntary)
      kind: f = fold, cc = check/call, cbr = bet/raise
      voluntary: preflop only, 1 if the player put money in beyond a forced blind
  wsop_hands(hand_id, event, variant, year, month, day, n_players)         WSOP 2023 Event 43
  wsop_results(hand_id, player, seat, starting_stack, finishing_stack, net_chips)
"""
import glob
import os
import sqlite3
import sys
import tomllib

SCHEMA = """
DROP TABLE IF EXISTS hands;
DROP TABLE IF EXISTS hand_players;
DROP TABLE IF EXISTS actions;
DROP TABLE IF EXISTS wsop_hands;
DROP TABLE IF EXISTS wsop_results;
CREATE TABLE hands(hand_id INTEGER PRIMARY KEY, source TEXT, n_players INTEGER,
                   sb REAL, bb REAL, year INTEGER, month INTEGER, day INTEGER);
CREATE TABLE hand_players(hand_id INTEGER, idx INTEGER, player TEXT);
CREATE TABLE actions(hand_id INTEGER, seq INTEGER, street TEXT, player TEXT,
                     kind TEXT, amount REAL, voluntary INTEGER);
CREATE TABLE wsop_hands(hand_id TEXT PRIMARY KEY, event TEXT, variant TEXT,
                        year INTEGER, month INTEGER, day INTEGER, n_players INTEGER);
CREATE TABLE wsop_results(hand_id TEXT, player TEXT, seat INTEGER, starting_stack INTEGER,
                          finishing_stack INTEGER, net_chips INTEGER);
CREATE INDEX idx_actions_player ON actions(player);
CREATE INDEX idx_actions_hand ON actions(hand_id);
CREATE INDEX idx_players_player ON hand_players(player);
CREATE INDEX idx_wsop_player ON wsop_results(player);
"""


def parse_actions(hand):
    """Yield (seq, street, player, kind, amount, voluntary) for each player action."""
    players = hand["players"]
    commit = {i + 1: float(b) for i, b in enumerate(hand["blinds_or_straddles"])}
    current_bet = max(commit.values())
    street_names = ["preflop", "flop", "turn", "river"]
    street = 0
    seq = 0
    for a in hand["actions"]:
        parts = a.split()
        if parts[0] == "d":
            if parts[1] == "db":  # board cards dealt, new street
                street += 1
                commit = {i: 0.0 for i in commit}
                current_bet = 0.0
            continue
        idx = int(parts[0][1:])
        kind = parts[1]
        if kind not in ("f", "cc", "cbr"):  # e.g. 'sm' show/muck lines are not betting actions
            continue
        amount = float(parts[2]) if len(parts) > 2 else None
        voluntary = None
        if street == 0:
            if kind == "cbr":
                voluntary = 1
            elif kind == "cc":
                voluntary = 1 if commit[idx] < current_bet else 0  # call vs. check
            else:
                voluntary = 0
        if kind == "cbr":
            commit[idx] = amount
            current_bet = amount
        elif kind == "cc":
            commit[idx] = current_bet
        seq += 1
        yield seq, street_names[min(street, 3)], players[idx - 1], kind, amount, voluntary


def load_handhq(con, sample_dir):
    n_hands = 0
    for path in sorted(glob.glob(os.path.join(sample_dir, "*.phhs"))):
        with open(path, "rb") as f:
            data = tomllib.load(f)
        source = os.path.basename(path)
        for h in data.values():
            if h.get("variant") != "NT":
                continue
            hid = int(h["hand"])
            blinds = [b for b in h["blinds_or_straddles"] if b]
            con.execute(
                "INSERT OR IGNORE INTO hands VALUES (?,?,?,?,?,?,?,?)",
                (hid, source, len(h["players"]), blinds[0], blinds[1] if len(blinds) > 1 else blinds[0],
                 h["year"], h["month"], h["day"]),
            )
            con.executemany(
                "INSERT INTO hand_players VALUES (?,?,?)",
                [(hid, i + 1, p) for i, p in enumerate(h["players"])],
            )
            con.executemany(
                "INSERT INTO actions VALUES (?,?,?,?,?,?,?)",
                [(hid, *row) for row in parse_actions(h)],
            )
            n_hands += 1
    return n_hands


def load_wsop(con, wsop_dir):
    n = 0
    for path in sorted(glob.glob(os.path.join(wsop_dir, "*.phh"))):
        with open(path, "rb") as f:
            h = tomllib.load(f)
        hid = os.path.splitext(os.path.basename(path))[0]  # e.g. 43-5-02-34-51 (event-day-time)
        con.execute("INSERT INTO wsop_hands VALUES (?,?,?,?,?,?,?)",
                    (hid, h.get("event"), h["variant"], h["year"], h["month"], h["day"], len(h["players"])))
        for i, (p, a, b) in enumerate(zip(h["players"], h["starting_stacks"], h["finishing_stacks"]), 1):
            con.execute("INSERT INTO wsop_results VALUES (?,?,?,?,?,?)", (hid, p, i, a, b, b - a))
        n += 1
    return n


def load(handhq_dir, wsop_dir, db_path):
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    a = load_handhq(con, handhq_dir)
    b = load_wsop(con, wsop_dir)
    con.commit()
    con.close()
    return a, b


if __name__ == "__main__":
    hq = sys.argv[1] if len(sys.argv) > 1 else "data/sample"
    ws = sys.argv[2] if len(sys.argv) > 2 else "data/wsop"
    db = sys.argv[3] if len(sys.argv) > 3 else "hands.db"
    a, b = load(hq, ws, db)
    print(f"loaded {a} HandHQ hands and {b} WSOP hands into {db}")
