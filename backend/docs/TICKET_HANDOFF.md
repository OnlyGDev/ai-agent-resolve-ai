# Reviewed support ticket handoff

Resolve AI should first ask one useful question, give a safe troubleshooting step where appropriate, and ask whether it helped. If the customer still needs follow-up or directly asks for a ticket, Resolve AI offers to draft one. The model cannot create a ticket: the app recognizes its standard offer or an explicit customer request even if the model words the answer differently, and “yes” after that offer or a direct request opens the editable review. That is not submission. “Yes, that fixed it” does not open a review.

## Code walkthrough

- `support_chat/knowledge/STUDIO_SHOP_ASSISTANT.md` contains the guidance and exact offer wording. `support_chat/apis.py` exposes a UI hint on the associated assistant message. An offer has no side effect.
- `support_tickets/apis.py` has a read-only draft GET and a protected confirmation POST under `/api/support/tickets/from-chat/{conversationId}/`. The draft starts from recent customer messages, never assistant claims. If AI is unavailable, **Report an issue** still opens a manual review. The customer can edit the subject, category and summary.
- The authenticated POST validates the confirmation and gets the customer, chat and optional order from the server. `support_tickets/services.py` locks the chat while it saves one ticket for that conversation. A repeated confirmation returns the same local reference; different content with the same request key is rejected. A model message cannot invoke the POST.
- The ticket is saved locally as **Pending** and appears under **Tickets** and in Django admin. Closed tickets stay out of the open list. Submitting closes the chat without a rating. If Zoho sync is enabled and the customer sees the disclosure before submitting, the ticket is sent by the [Zoho worker](ZOHO_DESK_SETUP.md). Human live chat and screenshot attachments are not enabled.

## Run and verify

Try **Get help → Report an issue** as a signed-in demo customer. If AI is enabled, describe an issue and see the offer when it cannot resolve the problem. Otherwise fill out the manual review. Close the form once without submitting, then reopen, edit and submit. Verify the local reference, the Tickets tab, and Django admin. Retry or reopen the review and confirm it shows the same reference. Ordinary dashboard visits, opening the draft and chatting should create no ticket.

Verified: 81 backend tests, 8 frontend tests, lint and build. A synthetic local ticket was confirmed in Zoho Desk as #102; the demo chat closed without a rating. A live sample slow-internet response stayed within the Studio Shop support scope.
