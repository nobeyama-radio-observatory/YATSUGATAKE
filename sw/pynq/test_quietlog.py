#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
"""制御の口の STATUS をログに書かない（--log-status で全部書く。2026-12-10）の試験。PL なし（specd --fake）。

    python3 test_quietlog.py            # 結果: 全部通過 / 不合格
- 既定: 答えが OK の STATUS と、それだけの接続の 接続・BYE・切断 は書かない。ほかの命令の接続は今までどおり全部書く。
  ERR の STATUS は書く（偽物では ERR の STATUS を作れないので、ここでは確かめない）
- --log-status: 今までどおり全部書く（陽性対照: 既定と同じ問い合わせで STATUS の行が出る）
- 数のまとめ（QUIET_SUMMARY_S ごと）は _quiet を直に呼んで確かめる
"""
import os
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FAIL = []


def check(name, ok, detail=""):
    print(("通過 " if ok else "不合格 ") + name + (f"（{detail}）" if detail and not ok else ""))
    if not ok:
        FAIL.append(name)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def session(port, lines):
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    f = s.makefile("rwb", buffering=0)
    out = []
    for ln in lines:
        s.sendall((ln + "\n").encode())
        out.append(f.readline().decode().strip())
    s.close()
    return out


def run(extra):
    cport, dport = free_port(), free_port()
    with tempfile.TemporaryDirectory() as tmp:
        logf = os.path.join(tmp, "specd.log")
        with open(logf, "w") as lf:
            p = subprocess.Popen([sys.executable, "specd.py", "--fake", "--cpu", "-1", "--rt", "0",
                                  "--ctrl-port", str(cport), "--data-port", str(dport)] + extra,
                                 cwd=HERE, stdout=lf, stderr=subprocess.STDOUT)
            try:
                for _ in range(200):
                    try:
                        socket.create_connection(("127.0.0.1", cport), timeout=0.2).close()
                        break
                    except OSError:
                        time.sleep(0.1)
                time.sleep(0.3)
                with open(logf) as f:
                    n0 = len(f.readlines())            # 起動の行と、待つための接続の行まで
                for _ in range(5):
                    rs = session(cport, ["STATUS", "BYE"])
                    assert rs[0].startswith("OK"), rs
                rs = session(cport, ["ID", "STATUS", "BYE"])
                session(cport, ["SHUTDOWN confirm=1"])
                p.wait(30)
            finally:
                if p.poll() is None:
                    p.kill()
            with open(logf) as f:
                return f.readlines()[n0:]


def main():
    q = run([])
    st = [l for l in q if "制御: STATUS" in l]
    conn = [l for l in q if "制御: 接続" in l]
    check("既定: OK の STATUS は書かない", not st, "".join(st))
    check("既定: ID を含む接続は 接続・ID・BYE・切断 を書く",
          any("制御: ID →" in l for l in q) and any("制御: BYE →" in l for l in q) and any("制御: 切断" in l for l in q))
    check("既定: STATUS だけの接続は 接続の行を書かない（ID の接続と SHUTDOWN の接続の 2 つだけ）", len(conn) == 2, "".join(conn))
    v = run(["--log-status"])
    check("--log-status: STATUS を全部書く（6 回以上）", sum("制御: STATUS" in l for l in v) >= 6)
    check("--log-status: 接続の行を全部書く（STATUS 5・ID・SHUTDOWN の 7 つ）", sum("制御: 接続" in l for l in v) == 7)

    # 数のまとめ
    import specd
    logs = []
    specd.log = lambda *a: logs.append(" ".join(map(str, a)))
    d = specd.Server.__new__(specd.Server)
    d._q = {"t0": None, "n": {}, "last": None}
    t = [1_800_000_000.0]
    real = specd.time.time
    specd.time.time = lambda: t[0]
    try:
        for i in range(3601):
            d._quiet("STATUS")
            t[0] += 1.0
    finally:
        specd.time.time = real
    check("まとめ: 1 時間ごとに 1 行（STATUS 3601 回）", len(logs) == 1 and "STATUS 3601 回" in logs[0], logs)
    print("結果: " + ("全部通過" if not FAIL else f"不合格 {len(FAIL)} 件"))
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
