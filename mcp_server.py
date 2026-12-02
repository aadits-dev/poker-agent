"""MCP server (F5): the poker tools offered over the Model Context Protocol (stdio transport).

Five typed tools. Every call must carry the session token (env POKER_MCP_TOKEN): the MCP client adds it itself and hides
it from the model. Inputs are validated and each rejection says what was wrong and how to fix it.
Tool descriptions come in two versions (env MCP_DESC=v1|v2) for the description-revision experiment.
"""
import hmac
import os
import sys
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

import tools

DESC = os.environ.get("MCP_DESC", "v2")
TOKEN = os.environ.get("POKER_MCP_TOKEN", "")

D = {
    "v1": {
        "list_top_players": "List players.",
        "compute_stat": "Compute a stat for a player.",
        "wsop_player_summary": "Summary for a WSOP player.",
        "wsop_biggest_swings": "Biggest swings.",
        "query_hands": "Run SQL.",
    },
    "v2": {
        "list_top_players": "List the HandHQ players with the most hands in the database, as {player, hands} records sorted "
                            "by hands. HandHQ player ids are opaque strings; call this first when the user gives no id. "
                            "limit is 1 to 20.",
        "compute_stat": "Compute a statistic for ONE HandHQ player id (not a WSOP name). stat='hands' counts hands dealt in, "
                        "'vpip' is the percent of hands with a voluntary preflop call or raise, 'pfr' is the percent of "
                        "hands with a preflop raise. Returns value, hands_counted and hands_matching. HandHQ has no "
                        "winnings or profit data.",
        "wsop_player_summary": "WSOP 2023 Event 43 chip results for ONE named player (for example 'Brian Rast'): hands "
                               "played, net_chips_total (finishing minus starting stacks, negative means a loss), and the "
                               "biggest single-hand win and loss. Use for any question about WSOP winnings or losses.",
        "wsop_biggest_swings": "Largest single-hand chip results across all WSOP 2023 Event 43 hands. direction='wins' for "
                               "the biggest gains, 'losses' for the biggest losses. Returns hand_id, player, net_chips. limit is 1 to 10.",
        "query_hands": "Read-only SQL for questions the other tools cannot answer. One SELECT only, 50 rows max. Tables: "
                       "hands, hand_players, actions (HandHQ), wsop_hands, wsop_results (WSOP).",
    },
}[DESC]

mcp = FastMCP("poker-hands")


def _auth(token):
    if not TOKEN or not hmac.compare_digest(str(token or ""), TOKEN):
        raise ValueError("Authentication failed: the session token is missing or wrong. The MCP client must send auth_token.")


def _check_choice(name, value, choices):
    if value not in choices:
        raise ValueError(f"Invalid {name} '{value}'. Use one of: {', '.join(choices)}.")


def _check_text(name, value, example):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string, for example '{example}'.")


def _unwrap(res):
    if isinstance(res, dict) and "error" in res:
        raise ValueError(res["error"])
    return res


@mcp.tool(description=D["list_top_players"])
def list_top_players(limit: Annotated[int, Field(description="How many players, 1 to 20")] = 5, auth_token: str = "") -> dict:
    _auth(auth_token)
    if not 1 <= int(limit) <= 20:
        raise ValueError("limit must be between 1 and 20.")
    return {"players": tools.list_top_players(limit)}


@mcp.tool(description=D["compute_stat"])
def compute_stat(player: Annotated[str, Field(description="HandHQ player id, an opaque string from list_top_players")],
                 stat: Annotated[str, Field(description="One of hands, vpip, pfr", json_schema_extra={"enum": ["hands", "vpip", "pfr"]})],
                 auth_token: str = "") -> dict:
    _auth(auth_token)
    _check_text("player", player, "KVjLBSZKFyXvYXYB5s8NgA")
    _check_choice("stat", stat, ("hands", "vpip", "pfr"))
    return _unwrap(tools.compute_stat(player, stat))


@mcp.tool(description=D["wsop_player_summary"])
def wsop_player_summary(player: Annotated[str, Field(description="WSOP player name, for example Brian Rast")],
                        auth_token: str = "") -> dict:
    _auth(auth_token)
    _check_text("player", player, "Brian Rast")
    return _unwrap(tools.wsop_player_summary(player))


@mcp.tool(description=D["wsop_biggest_swings"])
def wsop_biggest_swings(direction: Annotated[str, Field(description="wins or losses", json_schema_extra={"enum": ["wins", "losses"]})] = "wins",
                        limit: Annotated[int, Field(description="How many results, 1 to 10")] = 3,
                        auth_token: str = "") -> dict:
    _auth(auth_token)
    _check_choice("direction", direction, ("wins", "losses"))
    if not 1 <= int(limit) <= 10:
        raise ValueError("limit must be between 1 and 10.")
    return {"results": _unwrap(tools.wsop_biggest_swings(direction, limit))}


@mcp.tool(description=D["query_hands"])
def query_hands(sql: Annotated[str, Field(description="One SELECT statement")], auth_token: str = "") -> dict:
    _auth(auth_token)
    _check_text("sql", sql, "SELECT COUNT(*) FROM hands")
    return _unwrap(tools.query_hands(sql))


if __name__ == "__main__":
    if not TOKEN:
        sys.exit("POKER_MCP_TOKEN is not set: the server refuses to start without an authentication token.")
    mcp.run(transport="stdio")
