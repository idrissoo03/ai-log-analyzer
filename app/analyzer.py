"""Rule-based log analysis (no LLM): detect, categorize, group and mask."""
import re
from collections import Counter
from functools import reduce

LEVEL = re.compile(r"\b(ERROR|CRITICAL)\b")
TIMESTAMP = re.compile(r"^\[?\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d([.,]\d+)?(Z|[+-]\d\d:?\d\d)?\]?\s*")
CATEGORIES = {  # checked in this order, first match wins
    "database": r"database|\bdb\b|sql|postgres|mongo|redis|deadlock|query",
    "network": r"network|connection (refused|reset)|timeout|timed out|dns|socket|unreachable",
    "auth": r"\bauth|unauthori[sz]ed|forbidden|login|password|token|permission denied",
    "memory": r"memory|\boom|heap",
}
H = r"[0-9a-fA-F]{1,4}"  # one IPv6 group
MASKS = [  # repeats are bounded or behind a lookbehind, so a hostile line cannot stall the regex engine
    (r"://[^/\s:@]{0,100}:[^/\s@]{1,100}@", "://<secret>@"),
    (r"(?i)\bbearer\s+[\w.~+/=-]+", "Bearer <token>"),
    (r"(?<![\w-])eyJ[\w-]+\.[\w-]+\.[\w-]*", "<token>"),
    (r"\b(sk-[\w-]{16,}|gh[pousr]_\w{20,}|AKIA[0-9A-Z]{16}|[0-9a-fA-F]{32,})\b", "<token>"),
    (r"(?i)(password|passwd|pwd|token|secret|api[_-]?key|authorization)"  # key=value secrets
     r"(['\"]?\s{0,5}[=:]\s{0,5}['\"]?)(?!bearer|<)[^\s'\",;&]+", r"\1\2<secret>"),
    (r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(\.[\w-]{1,63}){1,8}", "<email>"),
    (r"(?<![\d.])(\d{1,3}\.){3}\d{1,3}(?!\.?\d)", "<ip>"),
    (rf"(?<![\w:])(({H}:){{7}}{H}|({H}:){{1,6}}(:{H}){{1,6}}|"  # full and shortened IPv6
     rf"::{H}(:{H}){{0,6}}|({H}:){{1,7}}:)(?![\w:])", "<ip>"),
]

def parse(lines):  # keep ERROR/CRITICAL lines; drop timestamps so repeats are identical
    return [TIMESTAMP.sub("", line.strip()) for line in lines if LEVEL.search(line)]

def mask(text):
    return reduce(lambda result, rule: re.sub(*rule, result), MASKS, text)
def categorize(messages):  # group identical errors, most frequent first
    return [{"category": next((name for name, rx in CATEGORIES.items() if re.search(rx, text, re.I)), "other"),
             "count": count, "message": mask(text)} for text, count in Counter(messages).most_common()]
