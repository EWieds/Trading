"""SwingDesk command line.

  swingdesk data [--refresh]            download/refresh price history (universe + SPY + VIX)
  swingdesk research [--strategies a,b] [--no-holdout] [--random-runs N]
  swingdesk confidence                  train + evaluate the confidence model (one-shot holdout)
  swingdesk scan | submit | reconcile | status
  swingdesk kill [--flatten] | unkill
  swingdesk mode ALERTS_ONLY|PAPER|LIVE_RESTRICTED [--confirm "phrase"]
  swingdesk demo [--force]              (re)seed demo data
  swingdesk serve [--port 8000]
"""
from __future__ import annotations

import argparse
import json
import sys

from .config import get_settings
from .logging_setup import setup_logging


def _svc():
    from .execution.service import TradingService
    s = get_settings()
    if s.demo_mode:
        from .api.app import service
        return service()
    return TradingService(s, demo=False)


def cmd_data(a):
    from .backtest.runner import load_dataset
    ds = load_dataset(get_settings(), refresh=a.refresh)
    print(f"{len(ds.bars)} symbols, {ds.calendar.min().date()} .. {ds.calendar.max().date()}")


def cmd_research(a):
    from .validation.pipeline import run_research
    strategies = a.strategies.split(",") if a.strategies else None
    out = run_research(get_settings(), strategies=strategies, evaluate_holdout=not a.no_holdout,
                       random_runs=a.random_runs)
    print(out["headline"])
    for x in out["strategies"]:
        print(f"  {x['strategy']:22s} {x['status']:9s} failed: {', '.join(x['failed_gates']) or '-'}")


def cmd_confidence(a):
    from .models.train import train_confidence
    rep = train_confidence(get_settings())
    print(rep["decision"]["reason"])


def cmd_status(a):
    print(json.dumps(_svc().status(), indent=1, default=str))


def cmd_scan(a):
    res = _svc().scan()
    print(f"{len(res)} signals, {sum(1 for r in res if r['decision'] == 'APPROVED')} approved")
    for r in res:
        print(f"  {r['decision']:8s} {r['symbol']:6s} {r['strategy']:20s} p={r['probability']:.2f} EV={r['ev']:+.2f}R "
              f"{'' if r['decision'] == 'APPROVED' else '| ' + '; '.join(r['reasons'][:2])}")


def cmd_submit(a):
    print(json.dumps(_svc().submit(enforce_fresh=True), indent=1, default=str))


def cmd_reconcile(a):
    print(json.dumps(_svc().reconcile(), indent=1, default=str))


def cmd_kill(a):
    print(json.dumps(_svc().kill(flatten=a.flatten, actor="cli"), indent=1))


def cmd_unkill(a):
    print(json.dumps(_svc().unkill(actor="cli"), indent=1))


def cmd_mode(a):
    print(json.dumps(_svc().set_mode(a.mode, confirmation=a.confirm, actor="cli"), indent=1, default=str))


def cmd_demo(a):
    from .demo import seed_demo
    print(seed_demo(get_settings(), force=a.force))


def cmd_serve(a):
    import uvicorn
    uvicorn.run("swingdesk.api.app:app", host=a.host, port=a.port, log_level="warning")


def main(argv=None):
    from dotenv import load_dotenv
    from .config import REPO_ROOT
    load_dotenv(REPO_ROOT / ".env")
    setup_logging("WARNING")
    p = argparse.ArgumentParser(prog="swingdesk", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("data"); x.add_argument("--refresh", action="store_true"); x.set_defaults(f=cmd_data)  # noqa: E702
    x = sub.add_parser("research"); x.add_argument("--strategies"); x.add_argument("--no-holdout", action="store_true")  # noqa: E702
    x.add_argument("--random-runs", type=int); x.set_defaults(f=cmd_research)  # noqa: E702
    sub.add_parser("confidence").set_defaults(f=cmd_confidence)
    for name, fn in (("status", cmd_status), ("scan", cmd_scan), ("submit", cmd_submit), ("reconcile", cmd_reconcile),
                     ("unkill", cmd_unkill)):
        sub.add_parser(name).set_defaults(f=fn)
    x = sub.add_parser("kill"); x.add_argument("--flatten", action="store_true"); x.set_defaults(f=cmd_kill)  # noqa: E702
    x = sub.add_parser("mode"); x.add_argument("mode"); x.add_argument("--confirm"); x.set_defaults(f=cmd_mode)  # noqa: E702
    x = sub.add_parser("demo"); x.add_argument("--force", action="store_true"); x.set_defaults(f=cmd_demo)  # noqa: E702
    x = sub.add_parser("serve"); x.add_argument("--port", type=int, default=8000); x.add_argument("--host", default="127.0.0.1")  # noqa: E702
    x.set_defaults(f=cmd_serve)
    a = p.parse_args(argv)
    a.f(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
