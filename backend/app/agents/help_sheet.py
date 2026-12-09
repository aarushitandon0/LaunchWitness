"""S27: the plain sentences the assistant may answer "how does LaunchWitness work?" questions from.

Every line below was checked against the real app: the `source` beside it names the frontend route /
component and the backend route / module that makes it true. Nothing here is aspirational — if the app
doesn't do it, it isn't on this list. `tests/test_s27_ask.py::test_every_help_sheet_route_exists` checks
that every `#/` path here is a real route of the frontend router (`App.tsx::parseRoute`).

The sheet reaches Claude as DATA inside `<help_sheet>`, never as instructions.
"""

# (sentence a shop owner can act on, where that behaviour lives)
LINES: list[tuple[str, str]] = [
    ("Every order that comes in is on your Orders page (#/b/{id}/orders), newest first, with the customer's name, "
     "phone, what they ordered and what they owe.",
     "App.tsx parseRoute '/b/<id>/orders' -> Orders.tsx; routers/businesses.py GET /api/businesses/{id}/orders"),
    ("We also email you every order as it arrives, so you don't have to keep the Orders page open.",
     "sites/orders.py order email via outbox.send(kind='order'); mail/layout.py"),
    ("On the Orders page you move an order along: New, then Confirmed, then Paid, then Done (or Cancelled).",
     "Orders.tsx status buttons; routers/businesses.py POST /api/businesses/{id}/orders/{order_id}/status"),
    ("Your shop's details page (#/b/{id}) is where you change your shop: its name, your words about it, your hours, "
     "where you deliver, how customers pay, and every item and price on your menu.",
     "App.tsx parseRoute '/b/<id>' -> Review.tsx; routers/businesses.py PUT /api/businesses/{id}"),
    ("After you change anything on your details page, press Save: your live shop page updates straight away.",
     "Review.tsx save button -> PUT /api/businesses/{id}; sites/render.py renders from the saved profile"),
    ("To stop taking orders for a few days without taking your shop down, tick “I'm taking a break” on your "
     "details page and give the day you're back.",
     "Review.tsx on_break + back-on date; sites/fulfilment.py on_break/break_line/break_refusal"),
    ("To take one item off sale for the day, tick “Sold out today” next to that item on your details page.",
     "ItemSelling.tsx sold_out checkbox; routers/businesses.py PUT /api/businesses/{id}/sold-out"),
    ("You can change how your shop looks — its colours, type and layout — from the look picker on your "
     "details page, or let us suggest one with “Design my shop”.",
     "Review.tsx look picker + Design my shop; routers/businesses.py PUT /theme, POST/PUT /design; sites/themes.py"),
    ("You can add photos of your items on your details page; we resize them for phones and remove any location "
     "information in them.",
     "Review.tsx photos; routers/businesses.py POST/DELETE /api/businesses/{id}/photos; app/photos.py"),
    ("Your report page (#/b/{id}/report) shows everything we checked, what we found, when we checked it, and what we "
     "fixed.",
     "App.tsx parseRoute '/b/<id>/report' -> Report.tsx; routers/report.py GET /api/businesses/{id}/report"),
    ("“Run checks now” on your report page checks everything again straight away.",
     "Report.tsx Run checks now; routers/report.py POST /api/businesses/{id}/checks"),
    ("From your report page you can make a share link: a read-only page of this proof, with no customer details on "
     "it, that you can send to anyone. You can turn the link off again at any time.",
     "Report.tsx SharePanel; routers/report.py GET/POST/DELETE /api/businesses/{id}/share; GET /r/{token}"),
    ("We check that your website opens every 15 minutes, and we check your email settings and send a test order once "
     "a day.",
     "monitor/scheduler.py QUICK_MINUTES=15 quick + daily rounds; Report.tsx 'Keeping an eye on it'"),
    ("That daily test order goes to LaunchWitness's own check mailbox, never to you, so it never clutters your inbox.",
     "proof.new_ticket(audience='check'); mystery.py reusable_order; S19B decision in PROGRESS.md"),
    ("Once a day we also visit your shop like a first-time customer on a phone — we call it the mystery shopper "
     "— and tell you anything that would confuse someone or stop them ordering. We never change your menu, "
     "prices or hours ourselves.",
     "agents/mystery.py; Report.tsx MysteryCard"),
    ("When a check fails, our Doctor looks first and can safely fix five kinds of problem by itself: putting your "
     "address back, putting your mail settings back, asking for a new security certificate, or undoing what the "
     "launch changed. Anything else needs you, and we give you the exact steps.",
     "agents/playbook.py PLAYBOOK (restore_backup, readd_mx, readd_email_auth, retry_certificate, repoint_site); "
     "agents/doctor.py"),
    ("The test order email has a “Yes, I got it” button. Press it once the email reaches you: that's the "
     "only way we can prove the email arrived in your inbox, not just that our mail server accepted it.",
     "Report.tsx GotItPage (#/got-it?token=); routers/proof POST /api/proof/confirm; report.py confirmed_by_you"),
    ("If our email isn't in your inbox, look in your Spam or Junk folder. If it's there, mark it “Not spam” "
     "and press “Yes, I got it” inside it, so our next emails come straight to your inbox.",
     "Report.tsx got-it card copy (S27); plain advice about the owner's own mail client, no app behaviour claimed"),
    ("Your report page shows how many days are left on your website name and your security certificate. The "
     "certificate renews by itself for free; a website name costs money, so we never renew or pay for anything "
     "ourselves — we remind you 30, 7 and 1 days before.",
     "renewals.py card(); Report.tsx RenewalsCard"),
    ("“My shops” (#/shops) lists every shop on your account, with a link to open or preview each one.",
     "App.tsx parseRoute '/shops' -> Account.tsx MyShopsPage; routers/businesses.py GET /api/businesses"),
    ("Your account page (#/account) is where you see the email address you sign in with, and where you can delete "
     "your account.",
     "App.tsx parseRoute '/account' -> Account.tsx AccountPage; routers/auth.py POST /api/account/delete-request"),
    ("You sign in by email: we send a link to your address and you open it. There is no password to remember.",
     "Account.tsx SignInPage (#/signin); routers/auth.py POST /api/auth/request-link, POST /api/auth/confirm"),
    ("If you need a person, use the contact form at the bottom of the LaunchWitness home page and our team will read "
     "it. Our team is also the only one who can pause or remove a shop.",
     "Landing.tsx contact form -> POST /api/contact; routers/admin POST /api/admin/businesses/{id}/pause"),
    ("We never change your menu, your prices, your hours or your words by ourselves, and we never spend money for "
     "you.",
     "CLAUDE.md hard rules; mystery.py 'Nothing is ever fixed automatically'; safety/spend_guard.py"),
]

SHEET_SOURCES = {line: source for line, source in LINES}


def sheet_text() -> str:
    """The sheet as plain lines, for the assistant's prompt. Sources stay in the code, not in the prompt."""
    return "\n".join(f"- {line}" for line, _source in LINES)
