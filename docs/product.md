# Porter

Porter is a facilities desk log for one office. Someone notices a problem and records it. The desk reads the list and marks the request open or closed when the work is done or still outstanding.

The app is a single shared desk. It has no accounts and no roles.

## Desk team

Three people work the desk. Their names are stored and shown on the requests page, in this order:

1. Alex Morgan
2. Priya Shah
3. Sam Okonkwo

A request does not name one of them as its owner. The names tell a visitor who works the desk.

## Request

| Field | Rule |
|---|---|
| Title | Required. At most 120 characters. Extra spaces inside the title collapse to one space. |
| Details | Required. At most 2000 characters. Leading and trailing space is removed. Line breaks inside the text stay. |
| Asked by | Required. At most 80 characters. This is the person who reported the problem, written as a name. |
| Location | Required. At most 80 characters. A room, a desk, or an entrance. |
| Status | `open` or `closed`. A new request is `open`. |
| Opened | Set when the request is saved. Shown as a date. |

A blank field, or a field of only spaces, is rejected with the message “{Field} is required.” A field over its limit is rejected with “{Field} must be {limit} characters or fewer.” Nothing is saved when validation fails. The form keeps what was typed.

## Status

From the request page:

- An open request can be marked closed.
- A closed request can be reopened.

There is no other status. Any other value is refused, and the request stays as it was.

## Pages

| Page | What it does |
|---|---|
| Requests (`/`) | Lists every request, newest first. Shows how many are open and how many are on the desk. Shows the desk team. Each title opens that request. |
| New request (`/requests/new`) | Form for title, details, asked by, and location. Saving opens the new request’s page. |
| Request (`/requests/{id}`) | Title, details, location, who asked, the date opened, and the status. The action is “Mark closed” or “Reopen”. |
| Missing request | A request id that does not exist returns “That request is not on the desk.” |

An empty desk says “No requests on the desk.”

## Starting data

A new database loads the three desk names and these six requests. Five are open. The meeting-room display is closed.

| Opened | Title | Asked by | Location | Status |
|---|---|---|---|---|
| 24 Nov 2026 | North entrance badge reader does not beep | Jordan Lee | Lobby | Open |
| 25 Nov 2026 | Chair wheel broken in room 4B | Morgan Patel | Room 4B | Open |
| 26 Nov 2026 | Lamp flickering over the finance desks | Riley Chen | Finance bay | Open |
| 26 Nov 2026 | Meeting room display has no signal | Casey Nguyen | Room 2A | Closed |
| 28 Nov 2026 | Kitchen faucet drip | Avery Shah | Kitchen | Open |
| 30 Nov 2026 | Air vent rattles in room 3C | Quinn Brooks | Room 3C | Open |

The list shows 30 Nov 2026 first. Deleting the database file and starting the app again restores this set. Requests added after that stay until the file is deleted.

## Tests the desk already has

- Saving a request shows it on the list and on its own page, open.
- A blank title is refused and nothing is added.
- A request can be marked closed and then reopened.
- A status other than open or closed is refused.
- An unknown request id is not found.
- A fresh database lists the desk team, six requests, and “5 open · 6 on the desk”.
