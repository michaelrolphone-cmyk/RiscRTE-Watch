#!/usr/bin/env python3
"""Test the trace helper against the selected Runtime SDK and its clock API."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--runtime', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)
app = args.runtime / 'sdk/app'
clock = app / 'RiscRuntimeClockV1.h'
if not clock.exists():
    clock = root / 'sdk/app/RiscRuntimeClockV1.h'
    proof = json.loads((clock.parent / 'RiscRuntimeClockV1.provenance.json').read_text())
    if hashlib.sha256(clock.read_bytes()).hexdigest() != proof['sha256']:
        raise ValueError('Runtime clock helper does not match its published identity')

test = root / 'tests/interaction_trace_test.c'
files = [test, root / 'apps/clock/interaction_trace.h', clock,
         app / 'RiscRuntimeV1.h', app / 'RiscDiagnosticCheckpointV1.h']
rows = []
with tempfile.TemporaryDirectory(dir=args.output) as scratch:
    # Keep a single Runtime API definition even when this SDK predates the
    # standalone helper. Quoted includes must resolve against the selected SDK.
    staged = Path(scratch)
    shutil.copyfile(clock, staged / clock.name)
    for sanitized in (False, True):
        binary = args.output / ('sanitized' if sanitized else 'normal')
        flags = ['-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-no-pie'] if sanitized else []
        cmd = ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', *flags,
               '-I'+str(staged), '-I'+str(app), '-I'+str(args.runtime/'sdk/driver'),
               str(test), '-o', str(binary)]
        subprocess.run(cmd, check=True)
        result = subprocess.run([binary], check=True, text=True, capture_output=True,
                                env={**os.environ, 'ASAN_OPTIONS': 'detect_leaks=0'})
        rows.append({'sanitized': sanitized, 'command': cmd, 'stdout': result.stdout})
        print(result.stdout, end='')
receipt = {'passed': True, 'tests': rows,
           'inputs': {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in files},
           'physical_verified': False,
           'scope': 'Helper timing, wrap, budget, legacy API and retained callback boundaries'}
(args.output/'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')
