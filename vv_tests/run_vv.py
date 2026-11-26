"""Runs the existing suite and the V&V suite, records per-test results and
line coverage (stdlib only: sys.settrace + code-object line tables)."""
import json
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)
TARGETS = [os.path.join(ROOT, n) for n in ("LibMiniGit.py", "GitCommands.py", "MiniGit.py")]

executed = {t: set() for t in TARGETS}


def tracer(frame, event, arg):
    fn = frame.f_code.co_filename
    if fn in executed:
        if event == "line":
            executed[fn].add(frame.f_lineno)
        return tracer
    return None


def executable_lines(path):
    with open(path, "rb") as f:
        code = compile(f.read(), path, "exec")
    lines = set()

    def walk(c):
        for _, _, ln in c.co_lines():
            if ln:
                lines.add(ln)
        for k in c.co_consts:
            if isinstance(k, types.CodeType):
                walk(k)
    walk(code)
    return lines


class Rec(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.rows = []

    def _add(self, test, status, detail=""):
        self.rows.append({"id": test.id().split(".")[-1], "class": test.id().split(".")[-2],
                          "status": status, "detail": detail.strip().splitlines()[-1] if detail.strip() else ""})

    def addSuccess(self, t): super().addSuccess(t); self._add(t, "PASS")
    def addFailure(self, t, e): super().addFailure(t, e); self._add(t, "FAIL", self._exc_info_to_string(e, t))
    def addError(self, t, e): super().addError(t, e); self._add(t, "ERROR", self._exc_info_to_string(e, t))


def run(suite_dir, pattern, top):
    suite = unittest.TestLoader().discover(suite_dir, pattern=pattern, top_level_dir=top)
    runner = unittest.TextTestRunner(resultclass=Rec, verbosity=0, stream=open(os.devnull, "w"))
    return runner.run(suite)


def snapshot():
    out = {}
    for t in TARGETS:
        ex = executable_lines(t)
        hit = executed[t] & ex
        out[os.path.basename(t)] = {"stmts": len(ex), "hit": len(hit),
                                    "pct": round(100 * len(hit) / len(ex), 1),
                                    "missed": sorted(ex - hit)}
    return out


def total(snap):
    s = sum(v["stmts"] for v in snap.values())
    h = sum(v["hit"] for v in snap.values())
    return {"stmts": s, "hit": h, "pct": round(100 * h / s, 1)}


if __name__ == "__main__":
    result = {}
    sys.settrace(tracer)
    r1 = run(os.path.join(ROOT, "tests"), "test_*.py", ROOT)
    sys.settrace(None)
    result["existing"] = {"run": r1.testsRun, "fail": len(r1.failures), "err": len(r1.errors), "cov": snapshot()}
    result["existing"]["total"] = total(result["existing"]["cov"])

    sys.settrace(tracer)
    r2 = run(HERE, "test_vv_cases.py", HERE)
    sys.settrace(None)
    result["vv"] = {"run": r2.testsRun, "fail": len(r2.failures), "err": len(r2.errors), "rows": r2.rows}
    result["combined"] = {"cov": snapshot()}
    result["combined"]["total"] = total(result["combined"]["cov"])

    with open(os.path.join(HERE, "vv_results.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)
    print("existing:", r1.testsRun, "tests,", result["existing"]["total"])
    print("vv:", r2.testsRun, "run, fail", len(r2.failures), "err", len(r2.errors))
    print("combined:", result["combined"]["total"])
    for k, v in result["combined"]["cov"].items():
        print(" ", k, v["hit"], "/", v["stmts"], v["pct"], "%")
    for r in sorted(r2.rows, key=lambda x: x["id"]):
        if r["status"] != "PASS":
            print(r["id"], r["status"], r["detail"][:110])
