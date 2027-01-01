"""Repairs the environment in .venv. Without --write it only says what it would do.

  python3 -m toolkit.repair                     what it would change
  python3 -m toolkit.repair --write             change it

It never changes your data, your configuration, your credentials or the system. For a problem with one of those it gives the repair step."""
import argparse
import sys

from . import doctor, environment as E


def main(argv=None):
    parser = argparse.ArgumentParser(prog="toolkit.repair", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="the configuration to check")
    parser.add_argument("--write", action="store_true", help="make the changes")
    args = parser.parse_args(argv)
    if E.too_old():
        return E.stop(E.too_old())
    steps = E.plan(*E.examine())
    if steps and not args.write:
        print("The repair would do this:\n" + "\n".join(f"- {step}" for step in steps) + "\n\nNothing has changed yet. To do it, add --write.")
    elif steps:
        try:
            E.make_ready(lambda text: print(f"==> {text}", flush=True))
        except E.Problem as problem:
            return E.stop(problem)
        print("The environment in .venv is ready.")
    else:
        print("The environment in .venv needs no repair.")
    others = [result for result in doctor.check(args.config) if result["status"] == "problem" and result["name"] != "Environment"]
    if others:
        print("\nThis command can't repair these:")
        doctor.show(others)
    return 1 if others or steps and not args.write else 0


if __name__ == "__main__":
    sys.exit(main())
