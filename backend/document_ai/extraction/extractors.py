from __future__ import annotations

import re
from dataclasses import dataclass

from document_ai.types import FieldCandidate, TextLine

MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

DATE_NUMERIC = re.compile(r"\b(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})\b")
DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DATE_TEXTUAL = re.compile(
    r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?,?\s+(\d{4})\b",
    re.IGNORECASE,
)

CERT_NUMBER = [
    re.compile(
        r"(?:certificate|cert\.?|registration|licen[cs]e|noc)\s*(?:no\.?|number|#|id)\s*[:\-]?\s*"
        r"([A-Z0-9][A-Z0-9/\-.]{2,30})",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:no\.?|number)\s*[:\-]\s*([A-Z]{1,6}[A-Z0-9/\-.]{3,30})"),
    re.compile(r"\b([A-Z]{2,6}/\d{4}/[A-Z0-9/\-]{2,20})\b"),
]

INSTITUTION_LABEL = re.compile(
    r"(?:name\s+of\s+(?:the\s+)?(?:institution|college|university)|institution\s+name|"
    r"college\s+name|issued\s+to)\s*[:\-]\s*(.+)",
    re.IGNORECASE,
)
# OCR often drops the word "name" or splits the label from its value.
INSTITUTION_LABEL_TOLERANT = re.compile(
    r"(?:institution|college|university)\s*(?:name)?\s*[:\-]\s*(.+)", re.IGNORECASE
)
INSTITUTION_SUFFIX = re.compile(
    r"^([A-Z][A-Za-z&.'\- ]{4,80}(?:Institute|College|University|Polytechnic|Academy|Vidyalaya)"
    r"[A-Za-z&.'\- ]{0,40})$"
)

FACULTY_COUNT = re.compile(
    r"(?:total\s+)?faculty\s*(?:strength|count|members|positions|details)?\s*[:\-]?\s*(\d{1,4})\b",
    re.IGNORECASE,
)
FACULTY_COUNT_ALT = re.compile(
    r"(?:number\s+of\s+faculty(?:\s+members)?|teaching\s+staff(?:\s+strength)?)\s*[:\-]?\s*(\d{1,4})\b",
    re.IGNORECASE,
)

DATE_CONTEXT = {
    "issue": ("issued", "issue date", "date of issue", "granted on", "valid from", "commencement"),
    "expiry": ("valid up to", "valid till", "valid until", "expiry", "expires", "expiration", "validity"),
}

# OCR frequently drops spaces ("ValidUpTo") and misreads i as l ("lssue").
# Context matching therefore runs on a compact, OCR-normalized form.
DATE_CONTEXT_COMPACT = {
    "issue": ("dateofissue", "issued", "issuedate", "grantedon", "validfrom", "commencement"),
    "expiry": ("validupto", "validtill", "validuntil", "expiry", "expires", "expiration", "validity"),
}


def _compact(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]", "", text.lower())
    return cleaned.replace("lssue", "issue").replace("0f", "of").replace("1ssue", "issue")


@dataclass
class ParsedDate:
    iso: str
    raw: str


def parse_dates(text: str) -> list[ParsedDate]:
    found: list[ParsedDate] = []
    for match in DATE_ISO.finditer(text):
        year, month, day = (int(part) for part in match.groups())
        if 1 <= month <= 12 and 1 <= day <= 31:
            found.append(ParsedDate(f"{year:04d}-{month:02d}-{day:02d}", match.group(0)))
    for match in DATE_NUMERIC.finditer(text):
        day, month, year = (int(part) for part in match.groups())
        if 1 <= month <= 12 and 1 <= day <= 31:
            found.append(ParsedDate(f"{year:04d}-{month:02d}-{day:02d}", match.group(0)))
    for match in DATE_TEXTUAL.finditer(text):
        day = int(match.group(1))
        month = MONTHS.get(match.group(2).lower().rstrip("."))
        year = int(match.group(3))
        if month and 1 <= day <= 31:
            found.append(ParsedDate(f"{year:04d}-{month:02d}-{day:02d}", match.group(0)))
    return found


def _clean_value(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip(" :;-,")


def _candidate(line: TextLine, field_name: str, value: str, extractor: str, confidence: float) -> FieldCandidate:
    return FieldCandidate(
        field_name=field_name,
        value=value,
        page=line.page,
        bbox=line.bbox,
        text=line.text,
        confidence=round(confidence, 4),
        extractor=extractor,
    )


def extract_fields(lines: list[TextLine]) -> list[FieldCandidate]:
    """Extract the supported field set: dates, certificate numbers, institution
    names and faculty counts. Each candidate carries the line it came from."""
    candidates: list[FieldCandidate] = []
    seen: set[tuple[str, str]] = set()
    previous_text = ""

    for line in lines:
        text = line.text
        lowered = text.lower()
        # A date value is frequently a separate OCR box from its label, so context
        # is read from this line and the one immediately above it.
        context = f"{lowered} {previous_text.lower()}"
        compact_context = _compact(text) + _compact(previous_text)

        # Certificate / registration numbers
        for pattern in CERT_NUMBER:
            match = pattern.search(text)
            if match:
                value = _clean_value(match.group(1)).upper().strip(".,;")
                if len(value) >= 4 and (("certificate_number", value) not in seen):
                    seen.add(("certificate_number", value))
                    candidates.append(
                        _candidate(line, "certificate_number", value, "regex.cert_number", line.confidence)
                    )
                break

        # Institution names
        match = INSTITUTION_LABEL.search(text) or INSTITUTION_LABEL_TOLERANT.search(text)
        value = None
        if match:
            value = _clean_value(match.group(1))
        else:
            stripped = _clean_value(text)
            suffix_match = INSTITUTION_SUFFIX.match(stripped)
            if suffix_match and not any(
                token in lowered for token in ("address", "affidavit", "certificate no")
            ):
                value = stripped
        if value and 3 <= len(value) <= 160 and ("institution_name", value) not in seen:
            seen.add(("institution_name", value))
            candidates.append(
                _candidate(line, "institution_name", value, "regex.institution_name", line.confidence)
            )

        # Faculty counts
        match = FACULTY_COUNT.search(text) or FACULTY_COUNT_ALT.search(text)
        if match:
            count = match.group(1)
            if ("faculty_count", count) not in seen:
                seen.add(("faculty_count", count))
                candidates.append(
                    _candidate(line, "faculty_count", count, "regex.faculty_count", line.confidence)
                )

        # Dates, classified by nearby wording
        for parsed in parse_dates(text):
            field_name = "document_date"
            if any(token in context for token in DATE_CONTEXT["expiry"]) or any(
                token in compact_context for token in DATE_CONTEXT_COMPACT["expiry"]
            ):
                field_name = "expiry_date"
            elif any(token in context for token in DATE_CONTEXT["issue"]) or any(
                token in compact_context for token in DATE_CONTEXT_COMPACT["issue"]
            ):
                field_name = "issue_date"
            if (field_name, parsed.iso) in seen:
                continue
            seen.add((field_name, parsed.iso))
            # Dates are the most error-prone OCR field; keep the line confidence.
            candidates.append(
                _candidate(line, field_name, parsed.iso, "regex.date", line.confidence)
            )
        previous_text = text

    return _deduplicate(candidates)


def _deduplicate(candidates: list[FieldCandidate]) -> list[FieldCandidate]:
    """Keep the highest-confidence candidate per field, preferring earlier pages."""
    best: dict[str, FieldCandidate] = {}
    for candidate in candidates:
        current = best.get(candidate.field_name)
        if current is None or (candidate.confidence, -candidate.page) > (current.confidence, -current.page):
            best[candidate.field_name] = candidate
    return list(best.values())
