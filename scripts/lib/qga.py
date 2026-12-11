#!/usr/bin/env python3
"""Minimal QEMU guest agent client for scripts/test-update-vm.sh.

    qga.py SOCKET exec [--timeout SECONDS] [--] COMMAND...
    qga.py SOCKET ping [--timeout SECONDS]

exec runs COMMAND with /bin/sh -c inside the guest (as root, through
guest-exec), polls guest-exec-status until it ends, decodes the base64
output and prints the guest's stdout to stdout and its stderr to stderr,
then "[exit N]" on stderr. Our exit code is the guest command's exit code
(128+signal if it was killed), or 255 if the agent could not be used.
"""
import base64
import json
import random
import socket
import sys
import time


class AgentError(Exception):
    pass


class Agent:
    def __init__(self, path, timeout):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(timeout)
        try:
            self.sock.connect(path)
        except OSError as e:
            raise AgentError(f"cannot connect to {path}: {e}")
        self.buf = b""

    def _send(self, obj):
        self.sock.sendall(json.dumps(obj).encode() + b"\n")

    def _read_json(self):
        while True:
            # The agent may prefix a reply with 0xff (guest-sync-delimited).
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                line = line.replace(b"\xff", b"").strip()
                if not line:
                    continue
                try:
                    return json.loads(line)
                except ValueError:
                    continue
            try:
                chunk = self.sock.recv(65536)
            except socket.timeout:
                raise AgentError("guest agent did not answer (not running yet?)")
            if not chunk:
                raise AgentError("guest agent closed the connection")
            self.buf += chunk

    def sync(self):
        # 0xff resets the agent's JSON parser after a half-sent request.
        self.sock.sendall(b"\xff")
        sid = random.randint(1, 2**31 - 1)
        self._send({"execute": "guest-sync-delimited", "arguments": {"id": sid}})
        while True:
            r = self._read_json()
            if r.get("return") == sid:
                return

    def call(self, cmd, args=None):
        req = {"execute": cmd}
        if args is not None:
            req["arguments"] = args
        self._send(req)
        r = self._read_json()
        if "error" in r:
            raise AgentError(f"{cmd}: {r['error'].get('desc', r['error'])}")
        return r.get("return")


def main(argv):
    if len(argv) < 3 or argv[2] not in ("exec", "ping"):
        print(__doc__, file=sys.stderr)
        return 255
    path, verb, rest = argv[1], argv[2], argv[3:]
    timeout = 600.0
    if rest[:1] == ["--timeout"]:
        timeout = float(rest[1])
        rest = rest[2:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    try:
        a = Agent(path, timeout=10)
        a.sync()
        if verb == "ping":
            a.call("guest-ping")
            print("guest agent OK")
            return 0
        if not rest:
            print("exec: give a command", file=sys.stderr)
            return 255
        cmd = " ".join(rest)
        pid = a.call("guest-exec", {"path": "/bin/sh", "arg": ["-c", cmd],
                                    "capture-output": True})["pid"]
        deadline = time.monotonic() + timeout
        delay = 0.05
        while True:
            st = a.call("guest-exec-status", {"pid": pid})
            if st.get("exited"):
                break
            if time.monotonic() > deadline:
                print(f"[timeout after {timeout:.0f}s; guest pid {pid} still running]",
                      file=sys.stderr)
                return 255
            time.sleep(delay)
            delay = min(delay * 2, 0.5)
    except AgentError as e:
        print(f"qga: {e}", file=sys.stderr)
        return 255
    out = base64.b64decode(st.get("out-data", ""))
    err = base64.b64decode(st.get("err-data", ""))
    sys.stdout.buffer.write(out)
    sys.stdout.flush()
    sys.stderr.buffer.write(err)
    if st.get("out-truncated") or st.get("err-truncated"):
        print("[output truncated by the guest agent]", file=sys.stderr)
    if "signal" in st:
        print(f"[killed by signal {st['signal']}]", file=sys.stderr)
        return 128 + int(st["signal"])
    code = int(st.get("exitcode", 255))
    print(f"[exit {code}]", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
