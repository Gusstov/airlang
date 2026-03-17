"""
AIR Language Benchmark Runner

Measures:
1. Token count for equivalent programs (AIR vs Python)
2. Correctness of AIR programs via interpreter
3. Ambiguity analysis
"""

import os
import sys
import subprocess
import re
import json
from pathlib import Path
from dataclasses import dataclass, field

ROOT = Path(__file__).parent
AIR_DIR = ROOT / "benchmarks" / "air"
PY_DIR  = ROOT / "benchmarks" / "python"


# ---------------------------------------------------------------------------
# Tokenization (approximate LLM token counts)
# ---------------------------------------------------------------------------

def count_tokens_approx(code: str) -> int:
    """
    Approximate LLM BPE token count.
    Rules of thumb from OpenAI tokenizer docs:
      - ~4 chars per token for English text
      - ~3 chars per token for code (more unique short tokens)
    We use a slightly more accurate heuristic:
      - Split on whitespace and punctuation boundaries
      - Each distinct code token ≈ 1 LLM token (short identifiers)
      - Longer identifiers count as ceil(len/4) tokens
    """
    # Strip comments
    code_no_comments = re.sub(r';[^\n]*', '', code)     # AIR comments
    code_no_comments = re.sub(r'#[^\n]*', '', code_no_comments)  # Python comments
    code_no_comments = re.sub(r'""".*?"""', '', code_no_comments, flags=re.DOTALL)  # docstrings

    # Split into code tokens (whitespace-separated, then split on parens/brackets)
    raw_tokens = re.findall(r'[()[\]{}]|"[^"]*"|[^\s()[\]{}"]+', code_no_comments)

    total = 0
    for t in raw_tokens:
        if len(t) <= 4:
            total += 1
        elif len(t) <= 8:
            total += 2
        elif len(t) <= 12:
            total += 3
        else:
            total += len(t) // 4 + 1
    return total


def count_structural_tokens(code: str) -> dict:
    """Counts different structural element types."""
    code_clean = re.sub(r';[^\n]*|#[^\n]*', '', code)
    return {
        'parens':        code_clean.count('(') + code_clean.count(')'),
        'brackets':      code_clean.count('[') + code_clean.count(']'),
        'keywords':      len(re.findall(r':[a-zA-Z_][a-zA-Z0-9_-]*', code_clean)),
        'identifiers':   len(re.findall(r'\b[a-z_][a-z0-9_-]*\b', code_clean)),
        'literals':      len(re.findall(r'\b\d+\.?\d*\b|"[^"]*"', code_clean)),
        'total_chars':   len(code_clean.replace('\n', '').replace(' ', '')),
        'total_lines':   len([l for l in code.split('\n') if l.strip() and not l.strip().startswith(';') and not l.strip().startswith('#')]),
    }


# ---------------------------------------------------------------------------
# Run programs
# ---------------------------------------------------------------------------

def run_air(path: Path) -> tuple[bool, str]:
    result = subprocess.run(
        [sys.executable, str(ROOT / "interpreter.py"), str(path)],
        capture_output=True, text=True, timeout=30
    )
    if result.returncode != 0:
        return False, result.stderr.strip()
    return True, result.stdout.strip()


def run_python(path: Path) -> tuple[bool, str]:
    result = subprocess.run(
        [sys.executable, str(path)],
        capture_output=True, text=True, timeout=30
    )
    if result.returncode != 0:
        return False, result.stderr.strip()
    return True, result.stdout.strip()


# ---------------------------------------------------------------------------
# Benchmark each pair
# ---------------------------------------------------------------------------

@dataclass
class BenchmarkResult:
    name: str
    air_tokens: int
    py_tokens: int
    air_struct: dict
    py_struct: dict
    air_ok: bool
    py_ok: bool
    air_output: str
    py_output: str
    outputs_match: bool
    notes: str = ""


def normalize_output(s: str) -> str:
    """Normalize output for comparison — handle float repr differences."""
    s = s.strip()
    # Normalize floats: 5.0 vs 5
    s = re.sub(r'\b(\d+)\.0\b', r'\1.0', s)
    # Remove spaces around commas
    s = re.sub(r'\s+', ' ', s)
    return s


def run_benchmark(name: str, air_path: Path, py_path: Path) -> BenchmarkResult:
    air_code = air_path.read_text()
    py_code  = py_path.read_text()

    air_tokens = count_tokens_approx(air_code)
    py_tokens  = count_tokens_approx(py_code)

    air_struct = count_structural_tokens(air_code)
    py_struct  = count_structural_tokens(py_code)

    air_ok, air_out = run_air(air_path)
    py_ok,  py_out  = run_python(py_path)

    # Outputs may differ in representation but be semantically equal
    match = normalize_output(air_out) == normalize_output(py_out)

    return BenchmarkResult(
        name=name,
        air_tokens=air_tokens,
        py_tokens=py_tokens,
        air_struct=air_struct,
        py_struct=py_struct,
        air_ok=air_ok,
        py_ok=py_ok,
        air_output=air_out,
        py_output=py_out,
        outputs_match=match,
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    pairs = []
    for air_file in sorted(AIR_DIR.glob("*.air")):
        stem = air_file.stem
        py_file = PY_DIR / (stem + ".py")
        if py_file.exists():
            pairs.append((stem, air_file, py_file))

    results = []
    print(f"\n{'='*70}")
    print(f"{'BENCHMARK':30} {'AIR':>8} {'PY':>8} {'RATIO':>8} {'AIR OK':>8} {'MATCH':>8}")
    print(f"{'='*70}")

    for name, air_path, py_path in pairs:
        r = run_benchmark(name, air_path, py_path)
        results.append(r)
        ratio = r.py_tokens / r.air_tokens if r.air_tokens > 0 else 0
        status = "YES" if r.outputs_match else "NO "
        air_status = "OK" if r.air_ok else "ERR"
        print(f"{name:30} {r.air_tokens:>8} {r.py_tokens:>8} {ratio:>8.2f}x {air_status:>8} {status:>8}")
        if not r.air_ok:
            print(f"  AIR ERROR: {r.air_output[:100]}")
        if not r.outputs_match and r.air_ok:
            print(f"  AIR: {r.air_output[:80]}")
            print(f"  PY:  {r.py_output[:80]}")

    print(f"{'='*70}")

    # Aggregate stats
    air_total = sum(r.air_tokens for r in results)
    py_total  = sum(r.py_tokens  for r in results)
    air_lines = sum(r.air_struct['total_lines'] for r in results)
    py_lines  = sum(r.py_struct['total_lines']  for r in results)
    correct   = sum(1 for r in results if r.air_ok)
    matching  = sum(1 for r in results if r.outputs_match)

    print(f"\nAGGREGATE SUMMARY")
    print(f"  Total AIR tokens:    {air_total}")
    print(f"  Total Python tokens: {py_total}")
    print(f"  Token ratio (Py/AIR): {py_total/air_total:.2f}x")
    print(f"  AIR lines of code:   {air_lines}")
    print(f"  Python lines of code:{py_lines}")
    print(f"  AIR correct runs:    {correct}/{len(results)}")
    print(f"  Output matches:      {matching}/{len(results)}")

    # Structural analysis
    print(f"\nSTRUCTURAL ANALYSIS (aggregate)")
    air_parens = sum(r.air_struct['parens'] for r in results)
    py_parens  = sum(r.py_struct['parens']  for r in results)
    air_kw     = sum(r.air_struct['keywords'] for r in results)
    py_kw      = sum(r.py_struct['keywords']  for r in results)
    print(f"  AIR paren pairs:     {air_parens//2}")
    print(f"  Python paren pairs:  {py_parens//2}")
    print(f"  AIR keyword tokens:  {air_kw}")
    print(f"  Python keyword tokens:{py_kw}")

    # Output JSON for further analysis
    data = [
        {
            "name": r.name,
            "air_tokens": r.air_tokens,
            "py_tokens": r.py_tokens,
            "ratio": r.py_tokens / r.air_tokens if r.air_tokens else 0,
            "air_ok": r.air_ok,
            "outputs_match": r.outputs_match,
            "air_lines": r.air_struct['total_lines'],
            "py_lines": r.py_struct['total_lines'],
        }
        for r in results
    ]
    out_path = ROOT / "benchmark_results.json"
    out_path.write_text(json.dumps(data, indent=2))
    print(f"\nResults saved to {out_path}")


if __name__ == "__main__":
    main()
