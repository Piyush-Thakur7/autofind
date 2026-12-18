#!/usr/bin/env python3
"""Portable entry point. Also used in isolated mode by both OS installers."""
import pathlib
import sys

if sys.version_info < (3, 10):
    raise SystemExit("autofind requires Python 3.10 or newer.")
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "scripts"))
for _stream in (sys.stdout, sys.stderr):
    _reconfig = getattr(_stream, "reconfigure", None)
    if callable(_reconfig):
        try:
            _reconfig(encoding="utf-8", errors="replace")
        except OSError:
            pass
if __name__ == "__main__":
    try:
        if sys.argv[1:2] in (["install"], ["uninstall"]):
            import setup_local
            setup_local.main()
        else:
            import autofind_cli
            raise SystemExit(autofind_cli.main())
    except (ValueError, OSError) as exc:
        raise SystemExit(f"autofind: {exc}")
    except __import__("subprocess").CalledProcessError as exc:
        raise SystemExit(f"Setup stopped with status {exc.returncode}")
