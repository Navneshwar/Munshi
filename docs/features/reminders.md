# Reminders and follow-ups

Munshi supports owner-created, dated follow-ups linked optionally to a product, customer, supplier,
request, sales bill, purchase bill, or price proposal. A reminder can be edited, snoozed, completed,
or cancelled. Each change is recorded in reminder history and the audit log.

The Reminders screen can link a reminder to a product, customer, supplier, or purchase bill and
navigate to the corresponding area. The API also accepts links to requests, sales bills, and price
proposals; the current screen does not offer selectors for those three target types.

Reminders prompt the owner to take action. They never place an order, change stock, alter a price,
or send a message automatically. Current list views include active, due, upcoming, completed,
cancelled, and all reminders.

The application does not yet generate reminders automatically from low stock, expiry, requests,
credit, or supplier follow-up. Those triggers need agreed timing rules before they can be scheduled
without guessing.
