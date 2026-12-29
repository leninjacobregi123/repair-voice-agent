"""Command line: python -m app <live|download|seed|call|case|cases|languages|day|schedule|failed-trace>"""
import os
import sys

from app import config
from app.agents.day_graph import run
from app.evaluation import scenarios
from app.evaluation.cases import run_case, speak_all_cases, write_report
from app.languages import LANGUAGES
from app.phone import ConsolePhone, ScriptedPhone
from app.storage import db
from app.storage.seed import seed

USAGE = """Usage: python -m app <command>
  live          talk to the agent in your browser: a live voice call
  download      get the AI models for all languages, or only some: download hi ta
  seed          reset the mock data
  call <id>     the same call by typing, for customer 1-10
  case <1-8>    run one test case, also in another language: case 6 ta
  cases         run all 8 test cases and write results/test_cases.md
  languages     speak the 8 cases with a computer voice in every language and write results/languages.md,
                or test only some: languages hi ta
  day           call all 10 customers, then fill free slots from the waiting list
  schedule      print tomorrow's schedule by technician
  failed-trace  break the language model on purpose to record a failed LangSmith trace"""


def print_schedule(rows: list[dict]) -> None:
    print("\nTOMORROW'S SCHEDULE")
    for r in rows:
        print(f"  {r['technician']:<7} {r['slot']}  {r['status']:<9} {r['customer']:<14} {r['reason'] or ''}")


def print_decisions(decisions: list[dict]) -> None:
    print("\nDECISIONS")
    for d in decisions:
        print(f"  {d['customer']:<14} {d['action']:<8} {'HUMAN' if d['human'] else '-':<6} {d['reason']}")


def main() -> int:
    command, *args = sys.argv[1:] or [""]
    if command == "live":
        from app.web.server import serve  # only the live call needs the voice libraries
        serve()
    elif command == "download":
        from app.voice.downloads import download
        download(args or list(LANGUAGES))
    elif command == "seed":
        seed()
        print("Mock data is ready.")
    elif command == "call" and args:
        if db.get_visit(int(args[0]))["slot"] is None:
            print("This visit has no slot any more. Reset the data first: python -m app seed")
            return 1
        result = run([int(args[0])], lambda _: ConsolePhone(), False, "live-call")
        print_decisions(result["decisions"])
    elif command == "case" and args:
        return 0 if run_case(int(args[0]), *args[1:])[1] else 1
    elif command == "cases":
        results = {n: run_case(n) for n in scenarios.CASES}
        write_report(results)
        passed = sum(ok for _, ok in results.values())
        print(f"\n{passed}/{len(results)} cases passed. Report: results/test_cases.md")
        return 0 if passed == len(results) else 1
    elif command == "languages":
        return 0 if speak_all_cases(args or list(LANGUAGES)) else 1
    elif command == "day":
        seed()
        result = run(db.booked_visit_ids(), lambda c: ScriptedPhone(scenarios.FULL_DAY[c], echo=True),
                     True, "full-day")
        print_decisions(result["decisions"])
        print_schedule(result["schedule"])
    elif command == "schedule":
        print_schedule(db.tomorrow_schedule())
    elif command == "failed-trace":
        os.environ["STRICT_ERRORS"] = "1"  # normally a model error becomes a human handoff
        config.BRAIN, config.LLM_MODEL = "llm", "model-that-does-not-exist"
        seed()
        try:
            run([1], lambda _: ScriptedPhone(["1", "Machine is not spinning"]), False, "failed-trace")
        except Exception as error:
            print(f"Failed as intended: {error}")
    else:
        print(USAGE)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
