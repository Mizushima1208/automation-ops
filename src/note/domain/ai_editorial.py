"""Publication checks for researched note articles (no network or side effects)."""
import re
from urllib.parse import urlsplit

STEPS = ("何に使えそう？", "おすすめと注意点", "まずこれから")
CRITERIA = ("evidence", "story", "specificity", "safety")
METHODOLOGY_HOSTS = {"sre.google", "docs.aws.amazon.com", "aws.amazon.com",
                     "www.nist.gov", "docs.github.com", "www.cftc.gov"}

def source_url(url, domains):
    if not isinstance(url, str) or len(url) > 360 or re.search(r'[\s<>"\x27\\\[\]()]', url):
        raise ValueError("invalid public source URL")
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc not in domains or u.path in ("", "/") or (u.query and not (u.netloc == "support.claude.com" and u.query == "version=published")):
        raise ValueError("source outside public official domains")
    return u

def verify_article(markdown, source_count, first):
    if not isinstance(markdown, str) or re.search(r'https?://|\[IMG:|<[^>]+>|\b\d{1,3}(?:\.\d{1,3}){3}\b', markdown, re.I):
        raise ValueError("unsafe or invalid article text")
    heads = list(re.finditer(r'^## ([^\n]+)$', markdown, re.M))
    intro = markdown[:heads[0].start()] if heads else ""
    if "FX" not in intro.upper() and "自動売買" not in intro:
        raise ValueError("FX operating context missing from opening")
    if (not markdown.startswith("# ") or tuple(x[1].strip() for x in heads) != (first, *STEPS)):
        raise ValueError("four editorial sections required")
    def size(value):
        return len(re.sub(r'\[\d+\]|[\s#*_`-]', '', value))
    sections = [markdown[h.end():heads[i+1].start() if i+1 < len(heads) else len(markdown)]
                for i,h in enumerate(heads)]
    if not 1100 <= sum(map(size, sections)) <= 3800 or any(size(s) < 140 for s in sections):
        raise ValueError("article or section does not meet editorial depth")
    refs = [int(v) for v in re.findall(r'\[(\d+)\]', markdown)]
    if (not refs or min(refs) < 1 or max(refs) > source_count or 1 not in refs or
            len(set(refs)) < 2 or not re.search(r'\[\d+\]', sections[0])):
        raise ValueError("insufficient or invalid source citations")
    return sorted(set(refs))

def verify_review(draft, result, count, first):
    if not isinstance(result, dict) or set(result) != {"markdown", "checks", "changes"}:
        raise ValueError("invalid review result")
    if result["checks"] != dict.fromkeys(CRITERIA, True) or any(result["checks"].get(k) is not True for k in CRITERIA):
        raise ValueError("editorial check did not pass")
    changes = result["changes"]
    if not isinstance(changes, list) or not 1 <= len(changes) <= 8 or any(
        not isinstance(x, str) or not x.strip() or len(x) > 220 for x in changes):
        raise ValueError("review did not record concrete changes")
    final = result["markdown"]
    if final == draft:
        raise ValueError("review did not revise draft")
    return verify_article(final, count, first)
