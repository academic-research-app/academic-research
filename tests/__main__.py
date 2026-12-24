"""python3 -m tests: runs each test class in its own process, several at the same time."""
import os
import re
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(name):
    start = time.monotonic()
    p = subprocess.run([sys.executable, '-X', 'faulthandler', '-W', 'ignore', '-m', 'unittest', name], cwd=HERE.parent, capture_output=True, text=True, timeout=300)
    return name, p.returncode, time.monotonic()-start, p.stderr


names = [f'tests.{f.stem}.{c}' for f in sorted(HERE.glob('test_*.py'))
         for c in re.findall(r'^class (\w+)\(.*\n(?:(?!class ).*\n)*?    def test', f.read_text(encoding='utf-8'), re.M)]
wanted = [n for n in names if not sys.argv[1:] or any(a in n for a in sys.argv[1:])]
jobs = max(1, min(6, (os.cpu_count() or 2)//2))
total = failures = 0
with ThreadPoolExecutor(jobs) as pool:
    for name, code, seconds, output in pool.map(run, wanted):
        ran = re.search(r'^Ran (\d+) test', output, re.M)
        total += int(ran[1]) if ran else 0
        failures += code != 0
        crash = f', closed by {signal.Signals(-code).name}' if code < 0 else ''      # faulthandler shows where, in the output
        print(f"{'ok  ' if code == 0 else 'FAIL'} {name} ({ran[1] if ran else 0} tests, {seconds:.1f}s{crash})")
        if code:
            print(output)
print(f'{total} tests, {failures} failing classes')
sys.exit(bool(failures or not total))
