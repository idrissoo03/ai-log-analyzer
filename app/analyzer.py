"""Rule-based log analysis. No LLM is used in this file."""
import re
from collections import Counter

LEVEL = re.compile(r"\b(ERROR|CRITICAL)\b")
TIMESTAMP = re.compile(r"^\[?\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d([.,]\d+)?(Z|[+-]\d\d:?\d\d)?\]?\s*")
CATEGORIES = {  # checked in this order, first match wins
    "database": r"database|\bdb\b|sql|postgres|mongo|redis|deadlock|query",
    "network": r"network|connection (refused|reset)|timeout|timed out|dns|socket|unreachable",
    "auth": r"\bauth|unauthori[sz]ed|forbidden|login|password|token|permission denied",
    "memory": r"memory|\boom|heap",
}
H = r"[0-9a-fA-F]{1,4}"  # one IPv6 group
# Repeats are bounded or guarded by a lookbehind so a hostile line cannot stall the regex engine.
MASKS = [
    (r"://[^/\s:@]{0,100}:[^/\s@]{1,100}@", "://<secret>@"),
    (r"(?i)\bbearer\s+[\w.~+/=-]+", "Bearer <token>"),
    (r"(?<![\w-])eyJ[\w-]+\.[\w-]+\.[\w-]*", "<token>"),
    (r"\b(sk-[\w-]{16,}|gh[pousr]_\w{20,}|AKIA[0-9A-Z]{16}|[0-9a-fA-F]{32,})\b", "<token>"),
    (r"(?i)(password|passwd|pwd|token|secret|api[_-]?key|authorization)"
     r"(['\"]?\s{0,5}[=:]\s{0,5}['\"]?)(?!bearer|<)[^\s'\",;&]+", r"\1\2<secret>"),
    (r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(\.[\w-]{1,63}){1,8}", "<email>"),
    (r"(?<![\d.])(\d{1,3}\.){3}\d{1,3}(?!\.?\d)", "<ip>"),
    (rf"(?<![\w:])(({H}:){{7}}{H}|({H}:){{1,6}}(:{H}){{1,6}}|"  # full and shortened IPv6
     rf"::{H}(:{H}){{0,6}}|({H}:){{1,7}}:)(?![\w:])", "<ip>"),
]


def parse(lines):
    """Keep ERROR/CRITICAL lines and drop timestamps so repeated errors are identical."""
    return [TIMESTAMP.sub("", line.strip()) for line in lines if LEVEL.search(line)]


def mask(text):
    for pattern, replacement in MASKS:
        text = re.sub(pattern, replacement, text)
    return text


def categorize(messages):
    """Group identical errors, most frequent first."""
    return [{"category": next((name for name, rx in CATEGORIES.items() if re.search(rx, msg, re.I)),
                              "other"), "count": count, "message": mask(msg)}
            for msg, count in Counter(messages).most_common()]
