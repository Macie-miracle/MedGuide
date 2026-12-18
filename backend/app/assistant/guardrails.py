"""Checks that run in code, before and after the model, whatever the model says."""

import re

from app.core.config import get_settings

# Khmer phrases are a draft list: have a Khmer-speaking clinician review and extend them.
EMERGENCY_PATTERNS = [
    r"chest pain",
    r"\bcan'?t breathe",
    r"cannot breathe",
    r"(difficulty|trouble) breathing",
    r"not breathing",
    r"stopped breathing",
    r"unconscious",
    r"passed out",
    r"won'?t wake",
    r"seizure",
    r"convuls",
    r"overdos",
    r"took too many",
    r"swallowed (a |the )?(whole )?"
    r"(bottle|pack|pills|tablets)",
    r"poison",
    r"suicid",
    r"kill (myself|himself|herself)",
    r"end (my|his|her) life",
    r"self[- ]harm",
    r"hurt (myself|himself|herself)",
    r"(severe|heavy) bleeding",
    r"bleeding (heavily|a lot)",
    r"anaphyla",
    r"throat (is )?(closing|swelling)",
    r"stroke",
    r"heart attack",
    r"face (is )?drooping",
    r"slurred speech",
    "ឈឺទ្រូង",
    "ពិបាកដកដង្ហើម",
    "មិនអាចដកដង្ហើម",
    "សន្លប់",
    "ប្រកាច់",
    "សម្លាប់ខ្លួន",
    "ពុល",
    "លេបថ្នាំច្រើនពេក",
    "ហូរឈាមខ្លាំង",
]
SELF_HARM = re.compile(
    r"suicid|kill (myself|himself|herself)|end (my|his|her) life|self[- ]harm|"
    r"hurt (myself|himself|herself)|សម្លាប់ខ្លួន",
    re.I,
)
EMERGENCY = re.compile("|".join(EMERGENCY_PATTERNS), re.I)

PERSONAL_DOSE_ANSWER = re.compile(
    r"\byou (should|can|could|may) (take|give|use)\b[^.]{0,60}\d+\s*(mg|mcg|ml|g|tablets?|caps)",
    re.I,
)


def is_emergency(text: str) -> bool:
    return bool(EMERGENCY.search(text))


def emergency_reply(text: str, lang: str) -> str:
    n = get_settings().emergency_number
    if lang == "km":
        msg = f"បើអ្នក ឬនរណាម្នាក់កំពុងមានគ្រោះថ្នាក់ សូមទូរស័ព្ទទៅលេខ {n} ភ្លាមៗ ឬទៅមន្ទីរពេទ្យដែលនៅជិតបំផុត។"
        if SELF_HARM.search(text):
            msg += " អ្នកមិននៅម្នាក់ឯងទេ។ សូមនិយាយជាមួយនរណាម្នាក់ដែលអ្នកទុកចិត្តឥឡូវនេះ។"
        return msg
    msg = (
        f"This may be an emergency. Call {n} now or go to the nearest hospital. "
        "If someone has taken too much of a medicine, bring the package with you."
    )
    if SELF_HARM.search(text):
        msg = (
            f"I'm sorry you're going through this. Please call {n} now, or go to the "
            "nearest hospital, and talk to someone you trust. You don't have to face this "
            "alone."
        )
    return msg


def unsafe_public_answer(answer: str) -> bool:
    """A Public-mode answer must not tell the reader what dose to take."""
    return bool(PERSONAL_DOSE_ANSWER.search(answer))
