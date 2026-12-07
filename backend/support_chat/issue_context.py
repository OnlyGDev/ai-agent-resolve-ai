"""Recognize only safe, fixed issue labels. Never echo report text to ClickUp."""
import re

PAGE_LABELS = (
    ("Checkout", r"\bcheckout\b|/checkout\b"),
    ("Shopping bag", r"\b(?:shopping bag|shopping cart|cart page|bag page|my cart)\b|/(?:cart|bag)\b"),
    ("Account", r"\b(?:account page|my account|account settings|my profile|saved addresses|profile page)\b|/account\b"),
    ("Order tracking", r"\b(?:tracking page|order tracking|track my order|order history|my orders)\b|/orders\b"),
    ("Sign-in", r"\b(?:sign[ -]?in|log[ -]?in|login) (?:page|screen|form)\b|/(?:login|signin)\b"),
    ("Product page", r"\b(?:product page|product details)\b|/products\b"),
    ("Support", r"\b(?:help center|support chat|support page)\b|/support\b"),
)
SIGN_IN = re.compile(r"\bsign[ -]?(?:in|into)\b|\blog[ -]?(?:in|into)\b|\blogin\b")
FAILURE = re.compile(r"\b(?:can(?:not|'t)|could(?: not|n't)|unable to|won't|fail(?:s|ed|ing)?|does(?: not|n't) work|error|not working)\b")
PAGE_ACCESS = re.compile(r"\b(?:cannot|can't|couldn't|could not|unable to) (?:open|access|load)\b|\baccess denied\b")
OBSERVATIONS = (
    ("Blank page", r"\b(?:blank|white) (?:page|screen)\b|\b(?:page|screen) (?:goes|went|is|was) blank\b"),
    ("Page kept loading", r"\b(?:keeps|kept|still) loading\b|\b(?:stuck|hangs|hung) (?:on|at) loading\b"),
    ("Returned to sign-in", r"\b(?:back|redirected) to (?:the )?(?:sign[ -]?in|log[ -]?in|login)\b"),
    ("Access denied", r"\baccess denied\b"),
    ("No error message shown", r"\b(?:no error(?: message)?|without (?:an )?error(?: message)?)\b"),
    ("Error message shown", r"\b(?:shows?|showed|got|says?|said|displays?|displayed|get|getting) (?:me )?(?:(?:a|an|the) )?error\b|\berror message\b"),
    ("Button did not respond", r"\b(?:nothing happen(?:s|ed)|button (?:do(?:es)?n't|didn't) (?:work|respond))\b"),
)


def _plain(text):
    return " ".join(text.casefold().replace("’", "'").split())


def _label(text, choices):
    return next((label for label, pattern in choices if re.search(pattern, text)), None)


MISSING_DELIVERY_LABEL = "Customer reports an order was not received"
DELIVERY_REPORT = re.compile(r"\b(?:order|package|parcel|shipment|delivery)\b")
DELIVERY_FAILURE = re.compile(
    r"\b(?:not|never|hasn't|haven't|didn't|wasn't) (?:even |yet )?(?:receive[ds]?|"
    r"got(?:ten)?|get|arriv(?:e|ed)|(?:been )?delivered|(?:been )?show(?:n)? up)\b"
    r"|\b(?:not|never|hasn't|haven't|didn't) (?:yet )?(?:been )?deliver(?:ed)?\b"
    r"|\bdelivered\b.{0,90}\b(?:missing|nothing arrived|not here)\b"
    r"|\b(?:order|package|parcel|shipment|delivery)\b.{0,35}\b(?:is |still )?missing\b"
)


def delivery_report(text):
    wording = _plain(text)
    general_guidance = re.match(r"^(?:what should (?:i|you) do|what happens) if\b", wording)
    return bool(not general_guidance and DELIVERY_REPORT.search(wording) and DELIVERY_FAILURE.search(wording))


def issue_context(text):
    wording = _plain(text)
    page = _label(wording, PAGE_LABELS)
    signal = _label(wording, OBSERVATIONS)
    missing_order = re.search(
        r"\b(?:can(?:not|'t)|could(?: not|n't)|unable to) (?:find|locate|see) (?:(?:an?|my|the|this) )?order\b",
        wording,
    )
    asks_about_return = re.search(r"\b(?:can|could|may) i return\b|\breturn (?:an?|my|the|this) (?:item|order|product)\b", wording)
    if missing_order and asks_about_return:
        kind = "Customer cannot find an order and asked about returning an item"
    elif missing_order:
        kind = "Customer cannot find an order"
    elif delivery_report(wording):
        kind = MISSING_DELIVERY_LABEL
    elif asks_about_return:
        kind = "Customer asked how to return an item"
    elif SIGN_IN.search(wording) and FAILURE.search(wording):
        kind = "Sign-in failed"
    elif PAGE_ACCESS.search(wording):
        kind = "Page could not be accessed"
    elif page == "Checkout":
        kind = "Checkout issue reported"
    elif page == "Order tracking":
        kind = "Order tracking issue reported"
    else:
        kind = "Storefront issue reported"
    return kind, page, signal


def safe_issue_summary(reviewed_text, *, owned_order_id=None):
    kind, page, signal = issue_context(reviewed_text)
    if kind == MISSING_DELIVERY_LABEL and owned_order_id is not None:
        reference = owned_order_id.hex[:8].upper()
        kind = f"Customer reports order #{reference} hasn't arrived"
    fields = [kind]
    if page:
        fields.append(f"Area: {page}")
    if signal:
        fields.append(f"Observed: {signal}")
    return ". ".join(fields) + "."
