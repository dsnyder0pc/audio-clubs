"""Phone numbers, written one way everywhere: 602-555-0123 (owner, 2026-12-16).

Only US numbers with an area code are taken: members typed them as 6025550123, 16025550123,
(602) 555-0123 or 602.555.0123, and all become 602-555-0123. International numbers are refused,
since calling them can be expensive, and so are numbers with too few or too many digits.
"""
import re
import unicodedata

PROBLEM = "Please enter a US phone number with its area code, like 602-555-0123. Leave out any extension or note."


def tidy(raw):
    """"" for no number, "602-555-0123" for a US number, or None if it can't be one."""
    # Spreadsheets and copied text carry invisible marks (direction marks, zero-width spaces).
    text = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00a0]", " ", unicodedata.normalize("NFKC", str(raw or ""))).strip()  # NFKC: full-width digits from some keyboards
    if not text:
        return ""
    if len(text) > 40 or re.search(r"[^\d\s().+-]", text):
        return None
    d = re.sub(r"\D", "", text)
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    if len(d) != 10 or (text.startswith("+") and not text[1:].lstrip().startswith("1")):
        return None
    return f"{d[:3]}-{d[3:6]}-{d[6:]}"


def tidy_or_keep(raw):
    """For records saved without a person typing them (the spreadsheet import, old data): the tidy
    form when there is one, else the text as it was, so nothing is lost."""
    t = tidy(raw)
    return t if t is not None else str(raw or "").strip()
