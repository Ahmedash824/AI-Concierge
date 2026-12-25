"""Built-in request fields (labels, questions, validation) and the sensitive-data guard."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

_DIGITS = re.compile(r"\d")
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


class FieldError(ValueError):
    """Value rejected; message is a key into ERRORS."""


def _clean(value: object) -> str:
    return str(value).translate(_AR_DIGITS).strip()


def v_name(value: object) -> str:
    s = re.sub(r"\s+", " ", _clean(value))
    if not 2 <= len(s) <= 80 or _DIGITS.search(s):
        raise FieldError("name")
    return s


def v_phone(value: object) -> str:
    s = _clean(value)
    digits = re.sub(r"\D", "", s)
    international = s.startswith(("+", "00"))
    if s.startswith("00"):
        digits = digits[2:]
    if not 8 <= len(digits) <= 15:
        raise FieldError("phone")
    return ("+" if international else "") + digits


def v_email(value: object) -> str:
    s = _clean(value).lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", s):
        raise FieldError("email")
    return s


def parse_date(value: object, today: date | None = None) -> date:
    s = _clean(value)
    today = today or date.today()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})", s)  # day/month without year -> next occurrence
    if m:
        d = date(today.year, int(m.group(2)), int(m.group(1)))
        return d if d >= today else date(today.year + 1, d.month, d.day)
    raise FieldError("date")


def v_date(value: object, today: date | None = None) -> str:
    try:
        d = parse_date(value, today)
    except (ValueError, OverflowError) as exc:
        raise FieldError("date") from exc
    if d < (today or date.today()):
        raise FieldError("date_past")
    return d.isoformat()


def v_time(value: object) -> str:
    s = _clean(value).lower().replace(".", ":")
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|ص|م|صباحا|مساء|مساءً)?", s)
    if not m:
        raise FieldError("time")
    h, minute, suffix = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if suffix in ("pm", "م", "مساء", "مساءً") and h < 12:
        h += 12
    if suffix in ("am", "ص", "صباحا") and h == 12:
        h = 0
    if not (0 <= h < 24 and 0 <= minute < 60):
        raise FieldError("time")
    return f"{h:02d}:{minute:02d}"


def v_guests(value: object) -> str:
    m = re.search(r"\d+", _clean(value))
    if not m or not 1 <= int(m.group()) <= 1000:
        raise FieldError("guests")
    return m.group()


def v_text(value: object) -> str:
    s = _clean(value)
    if len(s) > 500:
        raise FieldError("text")
    return s


@dataclass(frozen=True)
class FieldSpec:
    name: str
    label: dict[str, str]
    question: dict[str, str]
    hint: str  # for the extraction prompt
    validate: Callable[..., str]
    optional: bool = False


def _f(name, en, ar, q_en, q_ar, hint, validate, optional=False) -> FieldSpec:  # noqa: ANN001
    return FieldSpec(name, {"en": en, "ar": ar}, {"en": q_en, "ar": q_ar}, hint, validate, optional)


FIELDS: dict[str, FieldSpec] = {
    f.name: f
    for f in [
        _f("name", "Name", "الاسم", "May I have your full name?", "ممكن الاسم بالكامل؟", "guest full name", v_name),
        _f(
            "phone",
            "Phone",
            "رقم الهاتف",
            "What's the best phone number to reach you (with country code)?",
            "ما رقم الهاتف المناسب للتواصل معك (مع كود الدولة)؟",
            "phone number with country code if given",
            v_phone,
        ),
        _f(
            "email",
            "Email",
            "البريد الإلكتروني",
            "What's your email address?",
            "ما بريدك الإلكتروني؟",
            "email",
            v_email,
        ),
        _f(
            "date", "Date", "التاريخ", "Which date would you like?", "ما التاريخ المطلوب؟", "date as YYYY-MM-DD", v_date
        ),
        _f("time", "Time", "الوقت", "What time would suit you?", "ما الوقت المناسب لك؟", "time as HH:MM (24h)", v_time),
        _f(
            "check_in",
            "Check-in",
            "تاريخ الوصول",
            "What's your arrival (check-in) date?",
            "ما تاريخ الوصول؟",
            "arrival date as YYYY-MM-DD",
            v_date,
        ),
        _f(
            "check_out",
            "Check-out",
            "تاريخ المغادرة",
            "And your departure (check-out) date?",
            "وما تاريخ المغادرة؟",
            "departure date as YYYY-MM-DD",
            v_date,
        ),
        _f(
            "guests",
            "Guests",
            "عدد الأشخاص",
            "How many guests will there be?",
            "كم عدد الأشخاص؟",
            "number of guests as an integer",
            v_guests,
        ),
        _f(
            "notes",
            "Notes",
            "ملاحظات",
            "Any special requests or notes? (or say “no”)",
            "هل لديك أي طلبات أو ملاحظات خاصة؟ (أو قل «لا»)",
            "special requests / notes",
            v_text,
            optional=True,
        ),
    ]
}


def field_spec(name: str) -> FieldSpec:
    """Unknown field names from tenant.yaml become free-text fields with a generated label."""
    if name in FIELDS:
        return FIELDS[name]
    label = name.replace("_", " ").capitalize()
    return FieldSpec(name, {"en": label, "ar": label}, {"en": f"{label}?", "ar": f"{label}؟"}, label, v_text)


ERRORS = {
    "name": {"en": "That doesn't look like a name.", "ar": "يبدو أن هذا ليس اسماً صحيحاً."},
    "phone": {"en": "Please share a full phone number.", "ar": "من فضلك اكتب رقم هاتف كامل."},
    "email": {"en": "That email address doesn't look right.", "ar": "البريد الإلكتروني غير صحيح."},
    "date": {"en": "I couldn't read that date (e.g. 2027-01-15).", "ar": "لم أفهم التاريخ (مثال: 15/01/2027)."},
    "date_past": {"en": "That date is in the past.", "ar": "هذا التاريخ قد مضى."},
    "date_order": {"en": "Check-out must be after check-in.", "ar": "يجب أن يكون تاريخ المغادرة بعد تاريخ الوصول."},
    "time": {"en": "I couldn't read that time (e.g. 19:30).", "ar": "لم أفهم الوقت (مثال: 7:30 م)."},
    "guests": {"en": "Please give the number of guests.", "ar": "من فضلك اكتب عدد الأشخاص."},
    "text": {"en": "That's a bit long, could you shorten it?", "ar": "النص طويل قليلاً، ممكن تختصره؟"},
}

# --- sensitive data -----------------------------------------------------------------------------------
_DIGIT_RUN = re.compile(r"\d(?:[ -]?\d){12,}")
_DIGIT_WORD = re.compile(r"\S*\d\S*")
_SENSITIVE_WORDS = re.compile(
    r"\b(cvv|cvc|card number|credit card|passport (?:no|number)|national id)\b"
    r"|رقم البطاقة|الفيزا|رقم الجواز|الرقم القومي|كود الأمان",
    re.IGNORECASE,
)


def _luhn(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for i, ch in enumerate(digits):
        d = int(ch)
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _has_card(run: str) -> bool:
    """True if consecutive digit groups of `run` form a card number (it may be followed by a CVV or expiry)."""
    groups = re.split(r"[ -]", run)
    for i in range(len(groups)):
        digits = ""
        for group in groups[i:]:
            digits += group
            if len(digits) > 19:
                break
            if len(digits) >= 13 and _luhn(digits):
                return True
    return False


def _card_spans(text: str) -> list[tuple[int, int]]:
    # translating digits keeps every character position, so the spans are valid in the original text too
    return [m.span() for m in _DIGIT_RUN.finditer(text.translate(_AR_DIGITS)) if _has_card(m.group())]


def _mentions_secret(text: str) -> bool:
    """A CVV / card / passport / national ID mention together with some number."""
    return bool(_SENSITIVE_WORDS.search(text) and _DIGITS.search(text))


def contains_sensitive(text: str) -> bool:
    return bool(_card_spans(text)) or _mentions_secret(text)


def mask_sensitive(text: str) -> str:
    """Mask card, CVV and ID numbers (Latin or Arabic digits) before anything is stored or logged."""
    secret = _mentions_secret(text)
    for start, end in reversed(_card_spans(text)):
        text = f"{text[:start]}[redacted]{text[end:]}"
    # we can't tell which number is the CVV / ID, so mask them all
    return _DIGIT_WORD.sub("[redacted]", text) if secret else text


SENSITIVE_REPLY = {
    "en": (
        "For your security, please don't share card, CVV or ID numbers here — I've not stored them. "
        "Payment and ID checks are handled by our team in person."
    ),
    "ar": (
        "حفاظاً على أمانك، من فضلك لا تشارك أرقام البطاقات أو رمز الأمان أو أرقام الهوية هنا، ولم أقم بحفظها. "
        "يتم الدفع والتحقق من الهوية مع فريقنا مباشرة."
    ),
}
