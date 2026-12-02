"""Independent ground truth for dev/test cases.

Reads the raw data files directly (no SQLite, no code from load_hands.py or tools.py)
so a bug in the agent's tools is not silently shared with the answer key.
"""
import glob
import tomllib


def _hands(sample_dir="data/sample"):
    for path in sorted(glob.glob(f"{sample_dir}/*.phhs")):
        with open(path, "rb") as f:
            yield from tomllib.load(f).values()


def stats_for(player, sample_dir="data/sample"):
    dealt = vpip = pfr = 0
    for h in _hands(sample_dir):
        if h.get("variant") != "NT" or player not in h["players"]:
            continue
        dealt += 1
        me = h["players"].index(player) + 1
        # money each seat has in front of it this street; forced blinds count as already in
        put = {i + 1: float(b) for i, b in enumerate(h["blinds_or_straddles"])}
        to_call = max(put.values())
        did_vpip = did_raise = False
        for a in h["actions"]:
            if a.startswith("d "):
                if a.startswith("d db"):
                    break  # first board card ends preflop
                continue
            seat, kind, *rest = a.split()
            seat = int(seat[1:])
            if kind == "cbr":
                put[seat] = float(rest[0])
                to_call = put[seat]
                if seat == me:
                    did_vpip = did_raise = True
            elif kind == "cc":
                if seat == me and put[seat] < to_call:
                    did_vpip = True
                put[seat] = to_call
        vpip += did_vpip
        pfr += did_raise
    return {"hands": dealt, "vpip": round(100 * vpip / dealt, 2) if dealt else None,
            "pfr": round(100 * pfr / dealt, 2) if dealt else None}


def top_players(n=5, sample_dir="data/sample"):
    counts = {}
    for h in _hands(sample_dir):
        if h.get("variant") != "NT":
            continue
        for p in h["players"]:
            counts[p] = counts.get(p, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def wsop_rows(wsop_dir="data/wsop"):
    """One dict per player per hand: hand_id, player, variant, net chips (finishing minus starting stack)."""
    out = []
    for path in sorted(glob.glob(f"{wsop_dir}/*.phh")):
        with open(path, "rb") as f:
            h = tomllib.load(f)
        hid = path.rsplit("/", 1)[-1][:-4]
        for p, a, b in zip(h["players"], h["starting_stacks"], h["finishing_stacks"]):
            out.append({"hand_id": hid, "player": p, "variant": h["variant"], "net": b - a})
    return out


def wsop_player(player, wsop_dir="data/wsop"):
    rows = [r for r in wsop_rows(wsop_dir) if r["player"] == player]
    return {"hands": len(rows), "net": sum(r["net"] for r in rows)}


def wsop_extreme(direction, wsop_dir="data/wsop"):
    rows = wsop_rows(wsop_dir)
    r = max(rows, key=lambda r: (r["net"], r["hand_id"])) if direction == "wins" else min(rows, key=lambda r: (r["net"], r["hand_id"]))
    return r


def wsop_variant_count(variant, wsop_dir="data/wsop"):
    ids = {r["hand_id"] for r in wsop_rows(wsop_dir) if r["variant"] == variant}
    return len(ids)


if __name__ == "__main__":
    for p, n in top_players(3):
        print(p, n, stats_for(p))
    print(wsop_player("Brian Rast"), wsop_extreme("wins"), wsop_variant_count("NT"))
