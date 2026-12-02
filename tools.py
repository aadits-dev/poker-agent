"""Tools the agent can call. Each takes and returns plain JSON-serializable data.

Two data sources, both loaded into hands.db by load_hands.py:
  1. HandHQ hands (iPoker, no-limit hold'em, obfuscated players): actions only, no results.
  2. WSOP 2023 Event 43 hands (named public players): actions plus starting and finishing stacks.

How the tools connect:
  list_top_players -> player ids -> compute_stat(player, stat)            [HandHQ]
  wsop_player_summary(player), wsop_biggest_swings(direction, limit)      [WSOP chip results]
  lookup_hand(hand_id) -> raw actions of one HandHQ hand (evidence)
  query_hands(sql)     -> read-only SQL over both sources for anything else
Stats come from deterministic code here, never from the model's own arithmetic.
"""
import json
import re
import sqlite3

DB_PATH = "hands.db"
STATS = ("hands", "vpip", "pfr")


def _con():
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)  # read-only connection


def list_top_players(limit: int = 5):
    """HandHQ players with the most hands in the database."""
    limit = max(1, min(int(limit), 20))
    with _con() as c:
        rows = c.execute(
            "SELECT player, COUNT(*) n FROM hand_players GROUP BY player ORDER BY n DESC, player LIMIT ?",
            (limit,),
        ).fetchall()
    return [{"player": p, "hands": n} for p, n in rows]


def compute_stat(player: str, stat: str):
    """For a HandHQ player id. stat is one of: hands (hands dealt in), vpip (% of hands with a voluntary
    preflop call or raise), pfr (% of hands with a preflop raise)."""
    if stat not in STATS:
        return {"error": f"unknown stat '{stat}'. Supported: {', '.join(STATS)}"}
    with _con() as c:
        hands = c.execute("SELECT COUNT(*) FROM hand_players WHERE player=?", (player,)).fetchone()[0]
        if hands == 0:
            return {"error": f"no hands found for player '{player}'. Use list_top_players to see valid ids."}
        if stat == "hands":
            return {"player": player, "stat": "hands", "value": hands, "hands_counted": hands}
        if stat == "vpip":
            n = c.execute(
                "SELECT COUNT(DISTINCT hand_id) FROM actions WHERE player=? AND street='preflop' AND voluntary=1",
                (player,),
            ).fetchone()[0]
        else:
            n = c.execute(
                "SELECT COUNT(DISTINCT hand_id) FROM actions WHERE player=? AND street='preflop' AND kind='cbr'",
                (player,),
            ).fetchone()[0]
    return {"player": player, "stat": stat, "value": round(100.0 * n / hands, 2),
            "unit": "percent", "hands_counted": hands, "hands_matching": n}


def lookup_hand(hand_id: int):
    """Raw players and actions of one HandHQ hand."""
    with _con() as c:
        h = c.execute("SELECT hand_id, n_players, sb, bb, year, month, day FROM hands WHERE hand_id=?",
                      (int(hand_id),)).fetchone()
        if not h:
            return {"error": f"hand {hand_id} not found"}
        players = c.execute("SELECT idx, player FROM hand_players WHERE hand_id=? ORDER BY idx", (h[0],)).fetchall()
        acts = c.execute("SELECT seq, street, player, kind, amount FROM actions WHERE hand_id=? ORDER BY seq",
                         (h[0],)).fetchall()
    return {"hand_id": h[0], "n_players": h[1], "sb": h[2], "bb": h[3], "date": f"{h[4]}-{h[5]:02d}-{h[6]:02d}",
            "players": [{"seat": i, "player": p} for i, p in players],
            "actions": [{"seq": s, "street": st, "player": p, "kind": k, "amount": a} for s, st, p, k, a in acts]}


def wsop_player_summary(player: str):
    """WSOP 2023 Event 43 hands: for a named player, hands played, total net chips (finishing minus
    starting stack, summed over hands), and their biggest single-hand win and loss in chips."""
    with _con() as c:
        rows = c.execute("SELECT hand_id, net_chips FROM wsop_results WHERE lower(player)=lower(?)",
                         (player.strip(),)).fetchall()
        if not rows:
            known = [r[0] for r in c.execute("SELECT DISTINCT player FROM wsop_results ORDER BY player")]
            return {"error": f"no WSOP hands for '{player}'. Known WSOP players: {known}"}
        name = c.execute("SELECT player FROM wsop_results WHERE lower(player)=lower(?) LIMIT 1",
                         (player.strip(),)).fetchone()[0]
    best = max(rows, key=lambda r: r[1])
    worst = min(rows, key=lambda r: r[1])
    return {"player": name, "hands": len(rows), "net_chips_total": sum(r[1] for r in rows),
            "biggest_win": {"hand_id": best[0], "chips": best[1]},
            "biggest_loss": {"hand_id": worst[0], "chips": worst[1]}}


def wsop_biggest_swings(direction: str = "wins", limit: int = 3):
    """WSOP 2023 Event 43 hands: the largest single-hand chip results across all players.
    direction is 'wins' (largest gains) or 'losses' (largest losses)."""
    if direction not in ("wins", "losses"):
        return {"error": "direction must be 'wins' or 'losses'"}
    limit = max(1, min(int(limit), 10))
    order = "DESC" if direction == "wins" else "ASC"
    with _con() as c:
        rows = c.execute(
            f"SELECT r.hand_id, r.player, r.net_chips, h.variant FROM wsop_results r JOIN wsop_hands h "
            f"ON h.hand_id = r.hand_id ORDER BY r.net_chips {order}, r.hand_id LIMIT ?", (limit,)).fetchall()
    return [{"hand_id": h, "player": p, "net_chips": n, "variant": v} for h, p, n, v in rows]


def query_hands(sql: str):
    """Read-only SQL over hands, hand_players, actions (HandHQ) and wsop_hands, wsop_results (WSOP).
    One SELECT statement, 50 rows max."""
    import security
    return security.guarded_query(sql, DB_PATH)


REGISTRY = {
    "list_top_players": list_top_players,
    "compute_stat": compute_stat,
    "lookup_hand": lookup_hand,
    "wsop_player_summary": wsop_player_summary,
    "wsop_biggest_swings": wsop_biggest_swings,
    "query_hands": query_hands,
}


def call_tool(name: str, args: dict):
    fn = REGISTRY.get(name)
    if fn is None:
        return {"error": f"unknown tool '{name}'"}
    try:
        return fn(**args)
    except TypeError as e:
        return {"error": f"bad arguments: {e}"}
    except Exception as e:  # never crash the agent loop on a tool failure
        return {"error": f"{type(e).__name__}: {e}"}


if __name__ == "__main__":
    top = list_top_players(1)[0]
    print(json.dumps(top))
    print(json.dumps(compute_stat(top["player"], "vpip")))
    print(json.dumps(wsop_biggest_swings("wins", 1)))
