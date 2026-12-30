"""Windows scheduled entry. Runs under the current, non-elevated user."""
import contextlib
from datetime import datetime
from pathlib import Path
import os
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
LOG_DIR = ROOT / ".cache"
LOG_DIR.mkdir(exist_ok=True)

if __name__ == "__main__":
    with (LOG_DIR / "daily.log").open("a", encoding="utf-8", buffering=1) as stream:
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
            try:
                print(datetime.now().isoformat(timespec="minutes"), "starting")
                from tracker.__main__ import main
                if (LOG_DIR/"backfill.lock").exists() and "--limit" not in sys.argv:
                    sys.argv.extend(["--limit","0"])
                main()
                print(datetime.now().isoformat(timespec="minutes"), "finished")
            except Exception:
                traceback.print_exc()
                sys.exit(1)
