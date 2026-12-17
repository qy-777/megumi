"""Fetch pinned WebAssembly dependencies once at build time, never per experiment."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import time
import urllib.request

BASE = 'https://cdn.jsdelivr.net/pyodide/v0.29.3/full/'


def install(target):
    target.mkdir(exist_ok=True, parents=True)

    def fetch(filename, expected=None):
        dest = target / filename
        for attempt in range(4):
            try:
                if dest.exists():
                    data = dest.read_bytes()
                else:
                    with urllib.request.urlopen(BASE + filename, timeout=65) as response:
                        data = response.read()
                if expected and hashlib.sha256(data).hexdigest() != expected:
                    raise ValueError('invalid package checksum ' + filename)
                if not dest.exists():
                    dest.write_bytes(data)
                return data
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(2**attempt)

    lock = json.loads(fetch('pyodide-lock.json'))['packages']
    files = dict.fromkeys(['pyodide.js','pyodide.asm.js','pyodide.asm.wasm','python_stdlib.zip'])
    for name in ('numpy','pydantic','pyyaml','pydantic-core','typing-extensions','annotated-types','typing-inspection'):
        row = lock[name]
        files[row['file_name']] = row['sha256']
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, files.keys(), files.values()))


if __name__ == '__main__':
    install(Path('dist/lab/py'))
