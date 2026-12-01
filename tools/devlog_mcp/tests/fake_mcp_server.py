"""Minimal stdio MCP server used by the Story 0270 A4 tests.

The "jar" argument is a JSON file describing the server:
{"tools": [...], "capabilities": {...}, "fail_initialize": bool, "list_delay_ms": int}
"""
import json
import sys
import time

spec = json.loads(open(sys.argv[1], encoding="utf-8").read())


def reply(message_id, result):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": message_id, "result": result}) + "\n")
    sys.stdout.flush()


for line in sys.stdin:
    try:
        message = json.loads(line)
    except json.JSONDecodeError:
        continue
    method = message.get("method")
    if method == "initialize":
        if spec.get("fail_initialize"):
            sys.exit(3)
        reply(message["id"], {"protocolVersion": "2025-06-18", "capabilities": spec.get("capabilities", {}),
                              "serverInfo": {"name": "fake", "version": spec.get("version", "1")}})
    elif method == "tools/list":
        time.sleep(spec.get("list_delay_ms", 0) / 1000)
        reply(message["id"], {"tools": [{"name": name} for name in spec.get("tools", [])]})
    elif "id" in message:
        reply(message["id"], {})
