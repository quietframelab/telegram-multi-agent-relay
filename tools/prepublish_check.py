"""Run before any publish. Fails if a file that git would publish contains secrets or personal details.

Add your own ids, bot names and folder names to .private-denylist.txt (one per line, ignored by git).
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENERIC = {
    "telegram token": r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b",
    "api key": r"\b(sk-ant-api\d\d-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}|ghp_[A-Za-z0-9]{36})",
    "user profile path": r"(?i)[A-Z]:\\Users\\(?!someone\b)\w+|/(home|Users)/(?!someone\b)[a-z]\w+/",
    "real-looking email": r"[\w.+-]+@(?!example\.)[\w-]+\.(com|net|org|ca|hk)\b",
}


def published_files():
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT,
                         capture_output=True, check=True).stdout.decode("utf-8")
    return [ROOT / p for p in out.split("\0") if p and (ROOT / p).is_file()]


def main():
    denylist = ROOT / ".private-denylist.txt"
    private = [l.strip() for l in denylist.read_text(encoding="utf-8-sig").splitlines()
               if l.strip() and not l.startswith("#")] if denylist.exists() else []
    if not private:
        print("FAIL: .private-denylist.txt is missing or empty, so personal details cannot be checked.")
        return 1
    problems, files = [], published_files()
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        name = path.relative_to(ROOT).as_posix()
        for number, line in enumerate(text.splitlines(), 1):
            problems += ["%s:%d %s" % (name, number, label) for label, p in GENERIC.items() if re.search(p, line)]
            problems += ["%s:%d private entry #%d" % (name, number, i) for i, word in enumerate(private, 1)
                         if re.search(r"(?i)(?<![A-Za-z])%s(?![A-Za-z])" % re.escape(word), line)]
    for p in problems:
        print("FAIL " + p)
    print("%d file(s) checked, %d problem(s)" % (len(files), len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
