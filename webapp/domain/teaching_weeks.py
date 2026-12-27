"""Two recurring week types. Ambiguous ranges never release reservations."""
import re
import unicodedata


def parse_week(value):
    text = unicodedata.normalize("NFD", str(value or "").casefold())
    text = " ".join("".join(c for c in text if not unicodedata.combining(c)).split())
    text = text.strip(" .:;")
    if re.fullmatch(r"(?:(?:hoc )?tuan\s*:?[ ]*)?le|odd(?: weeks?)?", text):
        return "odd"
    if re.fullmatch(r"(?:(?:hoc )?tuan\s*:?[ ]*)?chan|even(?: weeks?)?", text):
        return "even"
    if text in ("", "hang tuan", "moi tuan", "tat ca", "weekly", "all"):
        return "all"
    return "review"


def patterns(data):
    return ("odd", "even") if any(x.get("week_pattern") in ("odd", "even")
                                 for x in data["sections"].values()) else ("all",)


def active(x, pattern):
    return pattern == "all" or x.get("week_pattern") not in ("odd", "even") or x["week_pattern"] == pattern


def overlap(x, y):
    return {x.get("week_pattern"), y.get("week_pattern")} != {"odd", "even"}


def split_rows(data, rows):
    for pattern in patterns(data):
        yield pattern, {i: row for i, row in rows.items() if active(data["sections"][i], pattern)}
