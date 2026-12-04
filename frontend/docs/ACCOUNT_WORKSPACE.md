# Studio Shop account workspace

The signed-in account now has a persistent desktop sidebar with a default avatar and the customer’s name, plus links to My profile, My orders, Saved addresses and Settings. On narrow screens it becomes a compact account panel above the page, not a drawer or popup. Receipts and tracking remain full pages inside this layout. Settings uses the existing sign-out action; there is no avatar upload or new security setting.

Order history filters: All orders, Processing, In transit, Delivered and Cancelled. Processing includes placed/preparing; In transit includes dispatched/out for delivery. A delayed order stays in the underlying delivery group and has a separate Delayed badge. An order without tracking appears in All orders with an unavailable status. Filtering is scoped to the current customer and runs before pagination; no shipment status changes. No migrations or carrier integration.

To verify: sign in locally, open Profile, Settings, Saved addresses, and My orders. Check the current page indicator and customer name; save a name change and confirm it appears in the sidebar. Open a receipt and tracking, switch the order filters, and check their empty states. Repeat at a narrow viewport. The test suite covers account-scoped filtering, filtering before pagination, and unknown filter handling.
