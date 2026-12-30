"""Scheduled, non-elevated Windows publisher. Credentials stay outside this checkout."""
import argparse
import contextlib
from datetime import datetime
import os
from pathlib import Path
import sys
import traceback

ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0,str(ROOT))
CACHE=ROOT/".cache"
CACHE.mkdir(exist_ok=True)


def main():
    import msvcrt
    from tracker.publisher import local
    parser=argparse.ArgumentParser()
    parser.add_argument("--import-only",action="store_true")
    parser.add_argument("--seconds",type=int,default=1320)
    args=parser.parse_args()
    # Scheduled runs never use paid or remote inference.
    os.environ.pop("ANALYSIS_API_KEY",None)
    os.environ["OLLAMA_HOST"]="http://127.0.0.1:11434"
    os.environ["ANALYSIS_MODEL"]="qwen3.5:9b"
    with (CACHE/"backfill.lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            print("Worker already active")
            return
        print(datetime.now().isoformat(timespec="seconds"),"starting")
        local(args.import_only,args.seconds)
        print(datetime.now().isoformat(timespec="seconds"),"finished")


if __name__=="__main__":
    log=CACHE/"backfill.log"
    if log.exists() and log.stat().st_size>5000000:
        log.replace(CACHE/"backfill.previous.log")
    with log.open("a",encoding="utf8",buffering=1) as stream:
        with contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):
            try:
                main()
            except Exception:
                traceback.print_exc()
                sys.exit(1)
