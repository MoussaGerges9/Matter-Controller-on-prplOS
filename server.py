#!/usr/bin/env python3
"""Minimal Matter Web UI server wrapping chip-tool over HTTP on port 8080."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import shutil
import subprocess
import threading

MAX_BODY_BYTES = 4096
CMD_LOCK = threading.Lock()


def resolve_chip_tool():
    """Return the path to the chip-tool binary."""
    env_path = os.environ.get("CHIP_TOOL")
    if env_path:
        return env_path
    for candidate in ("/usr/local/bin/chip-tool", "/usr/bin/chip-tool"):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return shutil.which("chip-tool") or "/usr/local/bin/chip-tool"


def parse_int(data, key, minimum, maximum=None):
    """Validate an integer field within [minimum, maximum]."""
    if key not in data:
        raise ValueError(f"Missing field: {key}")
    raw = data[key]
    if isinstance(raw, bool):
        raise ValueError(f"Invalid integer for {key}")
    try:
        val = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid integer for {key}") from exc
    if isinstance(raw, float) and raw != val:
        raise ValueError(f"Invalid integer for {key}")
    if val < minimum or (maximum is not None and val > maximum):
        hi = str(maximum) if maximum is not None else "inf"
        raise ValueError(f"{key} must be in [{minimum}, {hi}]")
    return val


def run_chip_tool(args, timeout):
    """Run chip-tool serialized by CMD_LOCK without a shell."""
    cmd = [resolve_chip_tool(), *args]
    with CMD_LOCK:
        try:
            res = subprocess.run(
                cmd,
                shell=False,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return {
                "ok": res.returncode == 0,
                "returncode": res.returncode,
                "command": " ".join(cmd),
                "stdout": res.stdout,
                "stderr": res.stderr,
            }
        except FileNotFoundError:
            return {
                "ok": False,
                "returncode": -1,
                "command": " ".join(cmd),
                "stdout": "",
                "stderr": f"Binary not found: {cmd[0]}",
            }
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "returncode": -1,
                "command": " ".join(cmd),
                "stdout": "",
                "stderr": f"Command timed out after {timeout} s",
            }


HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Matter Controller - prplOS</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 720px; margin: 2rem auto; padding: 0 1rem; background: #f4f6f8; color: #1b2430; }
  h1 { color: #1f3a5f; margin-bottom: 0.25rem; }
  .sub { color: #5b6777; margin-top: 0; }
  .card { background: #fff; border: 1px solid #d7dde4; border-radius: 6px; padding: 1rem 1.25rem; margin: 1rem 0; }
  h2 { margin-top: 0; font-size: 1.05rem; color: #1f3a5f; }
  .row { display: flex; flex-wrap: wrap; gap: 0.75rem; align-items: end; margin: 0.5rem 0; }
  label { display: flex; flex-direction: column; font-size: 0.85rem; color: #434e5c; gap: 0.25rem; }
  input[type=number] { width: 8rem; padding: 0.4rem 0.5rem; border: 1px solid #bfc8d2; border-radius: 4px; font-size: 0.95rem; }
  input[type=range] { width: 14rem; }
  button { background: #1f3a5f; color: #fff; border: 0; border-radius: 4px; padding: 0.5rem 0.9rem; font-size: 0.9rem; cursor: pointer; }
  button.sec { background: #3b597d; }
  button:disabled { opacity: 0.55; cursor: wait; }
  pre { background: #161b22; color: #e6edf3; padding: 0.85rem; border-radius: 4px; overflow-x: auto; font-size: 0.82rem; min-height: 5rem; white-space: pre-wrap; }
</style>
</head>
<body>
  <h1>Matter Controller on prplOS</h1>
  <p class="sub">Local chip-tool Web UI (port 8080)</p>

  <div class="card">
    <h2>1. Connect device (On-Network IP pairing)</h2>
    <div class="row">
      <label>Node ID <input id="pair-node" type="number" min="1" value="1"></label>
      <label>Passcode <input id="pair-pin" type="number" min="1" value="20202021"></label>
      <label>Discriminator <input id="pair-disc" type="number" min="0" max="4095" value="3840"></label>
      <button onclick="pairDevice(this)">Start IP Pairing</button>
    </div>
  </div>

  <div class="card">
    <h2>2. Device control</h2>
    <div class="row">
      <label>Node ID <input id="ctrl-node" type="number" min="1" value="1"></label>
      <label>Endpoint <input id="ctrl-ep" type="number" min="1" value="1"></label>
      <button onclick="sendOnOff('on', this)">On</button>
      <button class="sec" onclick="sendOnOff('off', this)">Off</button>
      <button onclick="sendOnOff('toggle', this)">Toggle</button>
    </div>
    <div class="row" style="margin-top:0.9rem;">
      <label>Level (1&ndash;254): <span id="lvl-lbl">128 (50%)</span>
        <input id="lvl-range" type="range" min="1" max="254" value="128" oninput="updateLevelLabel(this.value)">
      </label>
      <button onclick="sendLevel(this)">Apply</button>
    </div>
  </div>

  <div class="card">
    <h2>Command output</h2>
    <pre id="out">Ready.</pre>
  </div>

<script>
function updateLevelLabel(v) {
  var pct = Math.round((Number(v) / 254) * 100);
  document.getElementById('lvl-lbl').textContent = v + ' (' + pct + '%)';
}
async function postJson(path, body, btn) {
  var out = document.getElementById('out');
  if (btn) btn.disabled = true;
  out.textContent = 'Running ' + path + ' ...';
  try {
    var resp = await fetch(path, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    });
    var data = await resp.json();
    if (!resp.ok && data.error) {
      out.textContent = 'HTTP ' + resp.status + ': ' + data.error;
      return;
    }
    out.textContent =
      '$ ' + (data.command || '') + '\\n' +
      'exit: ' + data.returncode + (data.ok ? ' (OK)' : ' (ERROR)') + '\\n\\n' +
      (data.stdout || '') + (data.stderr ? '\\n[stderr]\\n' + data.stderr : '');
  } catch (err) {
    out.textContent = 'Request failed: ' + err;
  } finally {
    if (btn) btn.disabled = false;
  }
}
function pairDevice(btn) {
  postJson('/api/pair', {
    node_id: Number(document.getElementById('pair-node').value),
    passcode: Number(document.getElementById('pair-pin').value),
    discriminator: Number(document.getElementById('pair-disc').value)
  }, btn);
}
function sendOnOff(action, btn) {
  postJson('/api/onoff', {
    node_id: Number(document.getElementById('ctrl-node').value),
    endpoint: Number(document.getElementById('ctrl-ep').value),
    action: action
  }, btn);
}
function sendLevel(btn) {
  postJson('/api/level', {
    node_id: Number(document.getElementById('ctrl-node').value),
    endpoint: Number(document.getElementById('ctrl-ep').value),
    level: Number(document.getElementById('lvl-range').value)
  }, btn);
}
</script>
</body>
</html>
"""


class MatterHandler(BaseHTTPRequestHandler):
    """Handle dashboard HTML and chip-tool JSON API requests."""

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid Content-Length") from exc
        if length <= 0 or length > MAX_BODY_BYTES:
            raise ValueError(f"Body length must be in [1, {MAX_BODY_BYTES}]")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid JSON body") from exc
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def do_GET(self):
        if self.path not in ("/", "/index.html"):
            self._send_json(404, {"error": "Not found"})
            return
        body = HTML_PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        try:
            data = self._read_json()
            if self.path == "/api/pair":
                node_id = parse_int(data, "node_id", 1)
                passcode = parse_int(data, "passcode", 1)
                discriminator = parse_int(data, "discriminator", 0, 4095)
                result = run_chip_tool(
                    ["pairing", "onnetwork-long", str(node_id), str(passcode), str(discriminator)],
                    timeout=90,
                )
                self._send_json(200, result)
            elif self.path == "/api/onoff":
                node_id = parse_int(data, "node_id", 1)
                endpoint = parse_int(data, "endpoint", 1)
                action = data.get("action")
                if action not in ("on", "off", "toggle"):
                    raise ValueError("action must be on, off, or toggle")
                result = run_chip_tool(["onoff", action, str(node_id), str(endpoint)], timeout=30)
                self._send_json(200, result)
            elif self.path == "/api/level":
                node_id = parse_int(data, "node_id", 1)
                endpoint = parse_int(data, "endpoint", 1)
                level = parse_int(data, "level", 1, 254)
                result = run_chip_tool(
                    ["levelcontrol", "move-to-level", str(level), "0", "0", "0", str(node_id), str(endpoint)],
                    timeout=30,
                )
                self._send_json(200, result)
            else:
                self._send_json(404, {"error": "Not found"})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})

    def log_message(self, fmt, *args):
        """Keep stdout/stderr logs concise."""
        print(f"[web] {self.address_string()} - {fmt % args}", flush=True)


def main():
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), MatterHandler)
    print(f"Serving Matter Web UI on http://0.0.0.0:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
