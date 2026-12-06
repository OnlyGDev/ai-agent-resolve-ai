"""Deterministic intake for customer-reported issues."""
import re

from .issue_context import issue_context

ASK_FOR_DETAILS = "Sure. What happened?"
ASK_FOR_PAGE = "Which page were you on when it happened? The page name or path is enough. Leave out any account details."
ASK_FOR_RESULT = "What did you see after trying it? Share the error message or what the page did, without any passwords or codes."
OFFER_REVIEW = "Thanks. You can review and edit the details before anything is sent. Would you like me to draft a support ticket?"
CANCEL_INTAKE = "No problem. What else can I help with?"
CONTEXT_PROMPTS = {ASK_FOR_DETAILS, ASK_FOR_PAGE, ASK_FOR_RESULT}
REPORT_REQUEST = re.compile(
    r"(?:please )?(?:(?:(?:i'd like|i would like|i want|i need) to|"
    r"(?:can|could|may) i) )?report (?:an?|the|my) (?:issue|problem|bug)(?: please)?"
)
NO_DETAILS = {"yes", "yes please", "yeah", "yep", "sure", "okay", "ok", "thanks", "thank you"}
CANCEL = {"no", "no thanks", "never mind", "nevermind", "cancel", "forget it"}


def normalize_phrase(text):
    return " ".join(text.casefold().replace("’", "'").strip().rstrip(".!?").split())


def is_report_request(text):
    return REPORT_REQUEST.fullmatch(normalize_phrase(text)) is not None


def intake_reply(text, *, previous=None, previous_details=(), asked=()):
    phrase = normalize_phrase(text)
    if is_report_request(text):
        return ASK_FOR_DETAILS
    awaiting_details = previous in CONTEXT_PROMPTS
    if awaiting_details and phrase in CANCEL:
        return CANCEL_INTAKE
    if awaiting_details and (phrase in NO_DETAILS or not phrase):
        return previous
    kind, page, result = issue_context(" ".join((*previous_details, text)))
    is_access_issue = kind in {"Sign-in failed", "Page could not be accessed"}
    if not awaiting_details and not is_access_issue:
        return None
    vague_page = re.search(r"\b(?:this|that|a particular|the) (?:page|screen)\b", phrase)
    if not page and (is_access_issue or vague_page) and ASK_FOR_PAGE not in asked:
        return ASK_FOR_PAGE
    if not result and (is_access_issue or page or vague_page) and ASK_FOR_RESULT not in asked:
        return ASK_FOR_RESULT
    return OFFER_REVIEW
