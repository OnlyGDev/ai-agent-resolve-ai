"""Section retrieval over approved, shopper-visible demo articles only."""
import re
from dataclasses import dataclass
from pathlib import Path

from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.views.generic import View

ROOT = Path(__file__).parent / "knowledge" / "customer_help"
TICKET_FALLBACK = (
    "I couldn't find that detail in Studio Shop's help articles. "
    "Would you like me to draft a support ticket?"
)
# Each mapping names a stable anchor; deployed citations need not change when
# the heading or copy changes. Match the strongest phrase, then abstain on ties.
SOURCES = {
    "returns": {
        "demo-orders": (
            "return policy", "returns policy", "can i return", "how do i return", "return an item",
            "return an order", "return my order", "return this order", "return a product",
            "returns", "exchanges", "refunds", "refund policy", "get a refund", "return label",
            "return window", "return eligibility", "what qualifies for a return",
            "how many days do i have to return an order", "how long do i have to return an item",
        ),
        "start-a-return": ("start a return", "request an exchange", "open a return request", "request a return"),
        "damaged-or-wrong-item": (
            "arrived damaged", "damaged on arrival", "damaged item", "damaged product", "wrong item",
            "wrong product", "received a broken item", "arrived broken", "sent the wrong",
        ),
    },
    "shipping": {
        "tracking-a-demo-order": ("shipping policy", "how does shipping work", "track a demo order",
                                   "track an order", "shipping", "delivery estimates"),
        "tracking-statuses": ("tracking status mean", "tracking statuses", "what does in transit mean",
                              "what does processing mean", "what does out for delivery mean",
                              "what does shipped mean"),
        "late-delivery": ("what if an order is late", "late delivery guidance", "what if my order is late",
                          "what should i do if my order is late", "what to do about a late delivery",
                          "what should i do about a delayed order", "estimated date has passed"),
        "delivered-but-missing": ("delivered but i didn t get it", "delivered but i did not get it",
                                  "delivered but i haven t received it", "delivered but not received",
                                  "delivered but i did not receive it", "delivered but it hasn t arrived",
                                  "delivered but i never got it", "marked delivered but missing",
                                  "delivered but missing", "delivered but no package"),
    },
    "product-setup": {
        "finding-setup-instructions": ("product setup", "setup instructions", "product manual", "manufacturer instructions"),
        "setting-up-lights": ("set up studio lights", "set up a studio light", "studio light setup", "lighting setup"),
        "setting-up-microphones": ("set up a microphone", "set up my microphone", "microphone setup", "mic setup"),
        "setting-up-stands": ("set up a stand", "set up a light stand", "stand setup", "stabilize a stand"),
    },
}
TOPICS = re.compile(r"\b(returns?|refunds?|exchanges?|ship(?:ping)?|warrant(?:y|ies)|manuals?|setup instructions)\b", re.I)
DETAIL = re.compile(
    r"\b(how (?:much|many|long)|what (?:does|is) .* cost|international|overnight|expedited|"
    r"exception|deadline|warranty|warranties|free|fees?|cost|days|weeks|[0-9]+)\b|\bship to\b", re.I,
)
POLICY_INTENT = re.compile(r"\b(returns?|refunds?|exchanges?|warrant(?:y|ies))\b", re.I)
COVERED_DETAILS = {
    "how many days do i have to return an order",
    "how long do i have to return an item",
}
HEADING = re.compile(r"^## (.+) \{#([a-z-]+)\}[ \t]*$", re.M)


@dataclass(frozen=True)
class HelpSection:
    slug: str
    title: str
    section: str
    anchor: str
    passage: str
    details: tuple

    @property
    def citation(self):
        return {"label": self.title + " · " + self.section,
                "path": reverse("support-help-article", kwargs={"slug": self.slug}) + "#" + self.anchor}


def parse_details(blocks):
    """Render the small, escaped block subset used by our help Markdown."""
    for block in blocks:
        lines = block.splitlines()
        if len(lines) == 1 and block.startswith("### "):
            yield {"kind": "heading", "text": block[4:]}
        elif all(line.startswith("- ") for line in lines):
            yield {"kind": "bullets", "items": [line[2:] for line in lines]}
        elif all(re.match(r"^[0-9]+\. ", line) for line in lines):
            yield {"kind": "steps", "items": [line.split(". ", 1)[1] for line in lines]}
        else:
            yield {"kind": "paragraph", "text": " ".join(lines)}


def load_sections(slug):
    if slug not in SOURCES:
        return {}
    try:
        raw = (ROOT / (slug + ".md")).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return {}
    title, _, body = raw.partition("\n")
    headings = list(HEADING.finditer(body))
    anchors = [match[2] for match in headings]
    if not title.startswith("# ") or set(anchors) != set(SOURCES[slug]) or len(set(anchors)) != len(anchors):
        return {}
    sections = {}
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        passage = body[match.end():end].strip()
        if not passage:
            return {}
        summary, *details = re.split(r"\n[ \t]*\n", passage)
        sections[match[2]] = HelpSection(slug, title[2:], match[1], match[2], summary, tuple(parse_details(details)))
    return sections


def retrieve_help(question):
    """Return (section, in_scope); never invent a source or guess on a tie."""
    parts = " ".join(re.findall(r"[a-z0-9]+", question.lower()))
    scores = {
        (slug, anchor): max((len(phrase.split()) for phrase in phrases if f" {phrase} " in f" {parts} "), default=0)
        for slug, sections in SOURCES.items() for anchor, phrases in sections.items()
    }
    best = max(scores.values())
    in_scope = bool(best or TOPICS.search(parts))
    matches = [key for key, score in scores.items() if score == best]
    if (DETAIL.search(parts) and parts not in COVERED_DETAILS) or not best or len(matches) != 1:
        return None, in_scope
    slug, anchor = matches[0]
    return load_sections(slug).get(anchor), in_scope


def prioritizes_public_help(section, question):
    # A specific help match beats the broad order-status heuristic. Keep the
    # ordinary tracking shortcut account-scoped, and don't misroute an
    # unsupported return-policy detail just because it mentions an order.
    if section:
        return section.anchor != "tracking-a-demo-order"
    return bool(POLICY_INTENT.search(question))


ARTICLE_INTROS = {
    "returns": "Check what qualifies, learn how to start a request, and report damaged or incorrect items.",
    "shipping": "Read your tracking timeline and know what to check when a delivery is late or missing.",
    "product-setup": "Find the right manual and get started with studio lights, microphones, and stands.",
}


class HelpArticleView(View):
    http_method_names = ["get", "head"]

    def get(self, request, slug=None):
        library = {key: list(load_sections(key).values()) for key in SOURCES}
        articles = [
            {"slug": key, "title": sections[0].title, "intro": ARTICLE_INTROS[key], "count": len(sections)}
            for key, sections in library.items() if sections
        ]
        current = next((article for article in articles if article["slug"] == slug), None)
        if slug is not None and current is None:
            raise Http404
        index = articles.index(current) if current else None
        return render(request, "support_chat/help_center.html", {
            "articles": articles,
            "current": current,
            "sections": library.get(slug, []),
            "previous": articles[index - 1] if index is not None and index > 0 else None,
            "following": articles[index + 1] if index is not None and index + 1 < len(articles) else None,
        })
