# Studio Shop synthetic QA data

Run `python manage.py seed_studio_shop_qa --apply` from `backend/` on the
demo VPS. The command refuses other database targets and requires at least
20 available catalog variants. It does not deduct product stock.

The fixture creates 20 non-staff users named `[DEMO QA]`, using
`sample-v1-01@studio-shop.example` through
`sample-v1-20@studio-shop.example`. The reserved-domain accounts have no
password unless an operator privately provisions one for a test.
Fourteen have a combined 17 orders; the other six have none. Orders include
processing, in-transit, delayed, delivered, and cancelled scenarios. Delay
is calculated from dates and may change over time. The five sample support
tickets are local-only and never queue to Zoho.

The command preserves existing fixture records using deterministic keys and
checks that they still belong to the intended demo users. Rerunning it does
not reset passwords, statuses, or order timestamps.
