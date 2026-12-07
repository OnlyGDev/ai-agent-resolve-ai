"""Owner-scoped tracking answers. No order record is sent to OpenAI."""
from dataclasses import dataclass
import re
from uuid import UUID

from django.db.models import CharField
from django.db.models.functions import Cast
from django.utils import timezone

from orders.models import Order
from shipping.services import tracking_status

from .issue_context import delivery_report
from .models import ChatRole

ASK_REFERENCE = ("Which order do you mean? Share the order reference from My orders. "
                 "The first eight characters are enough.")
RETRY_REFERENCE = ("I couldn’t match that reference to an order in your account. "
                   "Check the reference in My orders and try again.")
AMBIGUOUS_REFERENCE = "More than one of your orders matches. Please share the full reference from your receipt."
OFFER = "Would you like me to draft a support ticket?"
REFERENCE_PROMPTS = {ASK_REFERENCE, RETRY_REFERENCE, AMBIGUOUS_REFERENCE}

FULL = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
REF = rf"(?:{FULL}|[0-9a-f]{{32}}|[0-9a-f]{{8}})"
REF_ONLY = re.compile(rf"^\s*(?:it(?:'s| is)\s+)?(?:order(?:\s+(?:id|ref(?:erence)?))?[\s:#-]*)?#?({REF})[.!]?\s*$", re.I)
INLINE_REF = re.compile(rf"(?:\border(?:\s+(?:id|ref(?:erence)?))?[\s:#-]+|#)({REF})(?![a-z0-9-])", re.I)
ORDER = re.compile(r"\b(?:orders?|shipment|package|parcel|delivery)\b", re.I)
STATUS = re.compile(r"\b(?:where|delay(?:ed)?|late|pending|status|track(?:ing)?|dispatched|shipped|arriv(?:e|ed|al)|days?|waiting|received|stuck|on the way)\b", re.I)
FOLLOWUP = re.compile(r"\b(?:why|when|what(?:'s| is) the delay|how long|any update|still waiting)\b", re.I)


@dataclass(frozen=True)
class OrderAnswer:
    text: str
    order_id: UUID | None = None


def answer_order_question(chat, current):
    previous = chat.messages.filter(sequence__lt=current.sequence).order_by("-sequence").first()
    waiting = bool(previous and previous.is_order_lookup and previous.text in REFERENCE_PROMPTS)
    text = current.text.replace("’", "'")
    match = REF_ONLY.fullmatch(text)
    reports_nonreceipt = delivery_report(text)
    status = reports_nonreceipt or (ORDER.search(text) and STATUS.search(text))
    follows_status = bool(chat.order_id and previous and previous.is_order_lookup and FOLLOWUP.search(text))
    if not (status or follows_status or (waiting and match)):
        if waiting and ORDER.search(text) and "reference" in text.lower():
            return OrderAnswer(ASK_REFERENCE)
        return None

    # Always constrain by the authenticated owner before checking any ID.
    scoped = Order.objects.filter(customer_id=chat.customer_id).select_related("shipment")
    inline = INLINE_REF.search(text) if status else None
    token = (match or inline).group(1) if (match or inline) else None
    if token:
        if len(token) == 8:
            rows = list(scoped.annotate(public_id=Cast("pk", output_field=CharField()))
                        .filter(public_id__istartswith=token)[:2])
            if len(rows) > 1:
                return OrderAnswer(AMBIGUOUS_REFERENCE)
            order = rows[0] if rows else None
        else:
            order = scoped.filter(pk=UUID(token)).first()
        if order is None:
            return OrderAnswer(RETRY_REFERENCE)
    elif chat.order_id:
        order = scoped.filter(pk=chat.order_id).first()
        if order is None:
            return OrderAnswer(ASK_REFERENCE)
    else:
        return OrderAnswer(ASK_REFERENCE)

    if waiting and not reports_nonreceipt:
        # Preserve the original complaint across follow-up reference attempts.
        prompts = (chat.messages.filter(sequence__lt=current.sequence, role=ChatRole.ASSISTANT)
                   .select_related("reply_to").order_by("-sequence")[:12])
        for prompt in prompts:
            if not prompt.is_order_lookup or prompt.text not in REFERENCE_PROMPTS:
                break
            if prompt.reply_to and delivery_report(prompt.reply_to.text):
                reports_nonreceipt = True
                break
    shipment = getattr(order, "shipment", None)
    latest = shipment.events.order_by("-occurred_at", "-pk").first() if shipment else None
    progress = tracking_status(shipment, latest.kind if latest else None)
    reference = str(order.pk)[:8].upper()
    if progress["state"] == "unavailable":
        return OrderAnswer(f"I found demo order #{reference}, but it has no tracking update. " + OFFER, order.pk)
    last = f" Latest recorded event: {latest.get_kind_display()}." if latest else ""
    if reports_nonreceipt and not progress["is_delayed"]:
        return OrderAnswer(
            f"Demo order #{reference} is marked {progress['label'].lower()}. "
            f"I’m sorry it hasn’t reached you. {OFFER}", order.pk,
        )
    if progress["is_delayed"]:
        estimate = timezone.localtime(shipment.expected_at).strftime("%b %d, %Y")
        return OrderAnswer(
            f"I’m sorry demo order #{reference} is delayed. Its estimated date was {estimate}."
            f"{last} The tracking record doesn’t give a reason for the delay. {OFFER}", order.pk,
        )
    return OrderAnswer(
        f"Demo order #{reference} is marked {progress['label'].lower()}.{last} "
        "I don’t have a verified reason for any additional wait. Use Track order for the full timeline.", order.pk,
    )
