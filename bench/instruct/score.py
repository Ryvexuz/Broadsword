"""Score instruction-following results mechanically.

Usage: python -I -B score.py <out-dir>
Reads the <case>__<provider>__<model>__<effort>.json files run.py wrote. Per result:
  PASS   every check of the case holds
  FAIL   at least one check broke on a usable answer
  ERROR  the model call failed (provider refusal, timeout, CLI error, no answer). Excluded from every total, listed
         separately: an error says nothing about instruction following. Its cost still counts in cost $.
Totals per (provider, model, effort): scored = PASS + FAIL, pass rate = PASS / scored, plus errors and cases not run.
"""
import importlib.util, json, pathlib, sys
from collections import defaultdict

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("instruct_checks", HERE / "checks.py")
CK = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CK)
_spec = importlib.util.spec_from_file_location("bench_cli_result", HERE.parent / "cli_result.py")
cli_result = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli_result)


def load_cases():
    return {c["id"]: c for c in json.loads((HERE / "cases.json").read_text(encoding="utf-8"))}


def classify(rec, case):
    """Returns ('PASS'|'FAIL'|'ERROR', [broken rules as (type, message)], error text)."""
    # Older records may have only call_failed. Explicit failure evidence always takes precedence.
    if rec.get("call_failed") is not False or rec.get("is_error") or rec.get("error"):
        return "ERROR", [], cli_result.diagnostic(rec.get("error") or "model call failed") or "model call failed"
    code = rec.get("exit")
    if code is not None and (type(code) is not int or code != 0):
        return "ERROR", [], f"non-zero exit {code}" if type(code) is int else "invalid exit code"
    if not isinstance(rec.get("answer"), str) or not rec["answer"].strip():
        return "ERROR", [], "missing or empty answer"
    broken = CK.grade(case, rec["answer"])
    return ("FAIL" if broken else "PASS"), broken, ""


def score_dir(out, cases):
    rows = []
    for f in sorted(out.glob("*.json")):
        if f.name.endswith(".raw.json"):
            continue
        rec = json.loads(f.read_text(encoding="utf-8"))
        if rec["case"] not in cases:
            sys.exit(f"{f.name}: unknown case {rec['case']!r}")
        status, broken, err = classify(rec, cases[rec["case"]])
        rows.append(dict(case=rec["case"], key=(rec["provider"], rec["model"], rec["effort"]), status=status,
                         broken=broken, error=err, cost=rec.get("cost_usd") or 0, wall=rec.get("wall_s") or 0))
    return rows


def totals(rows, cases):
    agg = defaultdict(lambda: dict(pass_=0, fail=0, errors=0, cost=0.0, wall=0.0, seen=set()))
    for r in rows:
        a = agg[r["key"]]
        if r["case"] in a["seen"]:
            raise ValueError(f"duplicate case {r['case']} for {r['key']}")
        a["cost"] += r["cost"]
        a["seen"].add(r["case"])
        if r["status"] == "ERROR":
            a["errors"] += 1
            continue
        a["wall"] += r["wall"]
        a["pass_" if r["status"] == "PASS" else "fail"] += 1
    out = {}
    for k, a in agg.items():
        scored = a["pass_"] + a["fail"]
        out[k] = dict(passed=a["pass_"], failed=a["fail"], scored=scored, errors=a["errors"],
                      rate=(a["pass_"] / scored) if scored else None, cost=a["cost"], wall=a["wall"],
                      not_run=len(cases) - len(a["seen"]))
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    cases = load_cases()
    rows = score_dir(pathlib.Path(sys.argv[1]), cases)
    if not rows:
        sys.exit("no result files in that folder")
    try:
        summary = totals(rows, cases)
    except ValueError as e:
        sys.exit(str(e))
    for r in sorted(rows, key=lambda r: (r["key"], r["case"])):
        why = "; ".join(f"{t}: {m}" for t, m in r["broken"]) if r["status"] == "FAIL" else r["error"][:150]
        print(f"{r['case']:<24} {'/'.join(r['key']):<40} {r['status']:<6} {why}")
    print()
    print(f"{'provider/model/effort':<40} {'pass':<5} {'fail':<5} {'scored':<7} {'rate':<7} {'errors':<7} {'not run':<8} {'cost$':<8} {'avg s'}")
    for k, t in sorted(summary.items()):
        rate = "n/a" if t["rate"] is None else f"{t['rate'] * 100:.0f}%"
        avg = f"{t['wall'] / t['scored']:.1f}" if t["scored"] else "n/a"
        print(f"{'/'.join(k):<40} {t['passed']:<5} {t['failed']:<5} {t['scored']:<7} {rate:<7} {t['errors']:<7} {t['not_run']:<8} {t['cost']:<8.4f} {avg}")


if __name__ == "__main__":
    # Redirected Windows streams may use a code page that cannot print the evidence.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
