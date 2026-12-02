"""MCP client used by the agent (F5). Starts mcp_server.py over stdio, injects the session token into every call (the model
never sees it), turns the server's typed tool schemas into Gemini function declarations, and exposes a synchronous
call(name, args) so the agent loop can use it as its tool runner."""
import asyncio
import atexit
import json
import os
import secrets
import sys
import threading

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

_session = None


class MCPSession:
    def __init__(self, desc=None, token=None):
        self.token = token or secrets.token_hex(16)
        self.desc = desc or os.environ.get("MCP_DESC", "v2")
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self._run(self._connect())

    def _run(self, coro, timeout=60):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    async def _connect(self):
        from contextlib import AsyncExitStack
        self.stack = AsyncExitStack()
        params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"],
                                       env={**os.environ, "POKER_MCP_TOKEN": self.token, "MCP_DESC": self.desc})
        r, w = await self.stack.enter_async_context(stdio_client(params))
        self.session = await self.stack.enter_async_context(ClientSession(r, w))
        await self.session.initialize()
        self.tool_list = (await self.session.list_tools()).tools

    def schemas(self):
        """Typed tool schemas as served by the MCP server (the auth token field is removed: the client supplies it)."""
        out = []
        for t in self.tool_list:
            s = json.loads(json.dumps(t.inputSchema))
            s.get("properties", {}).pop("auth_token", None)
            s["required"] = [r for r in s.get("required", []) if r != "auth_token"]
            out.append({"name": t.name, "description": t.description, "schema": s})
        return out

    def gemini_tools(self):
        from google.genai import types
        decls = []
        for t in self.schemas():
            props = {}
            for k, v in t["schema"].get("properties", {}).items():
                props[k] = types.Schema(type={"string": "STRING", "integer": "INTEGER", "number": "NUMBER"}.get(v.get("type"), "STRING"),
                                        description=v.get("description"), enum=v.get("enum"))
            decls.append(types.FunctionDeclaration(
                name=t["name"], description=t["description"],
                parameters=types.Schema(type="OBJECT", properties=props, required=t["schema"].get("required") or None)))
        return [types.Tool(function_declarations=decls)]

    def call(self, name, args, send_token=True):
        async def go():
            a = dict(args)
            if send_token:
                a["auth_token"] = self.token
            return await self.session.call_tool(name, a)
        try:
            res = self._run(go())
        except Exception as e:  # server unreachable or timed out
            return {"error": f"{type(e).__name__}: {e}", "transient": isinstance(e, (TimeoutError, ConnectionError))}
        text = "".join(getattr(c, "text", "") for c in res.content)
        if res.isError:
            return {"error": text}
        sc = getattr(res, "structuredContent", None)
        if sc is not None:
            return sc
        try:
            data = json.loads(text)
        except ValueError:
            return {"result": text}
        return data

    def close(self):
        try:
            self._run(self.stack.aclose(), 10)
        except Exception:
            pass


def get_session():
    global _session
    if _session is None:
        _session = MCPSession()
        atexit.register(_session.close)
    return _session
