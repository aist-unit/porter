# Porter

Porter is the facilities desk log. People record something that needs attention — a badge reader, a chair, a lamp — and the desk can see the list and mark a request open or closed.

There is no login. One shared desk uses the app.

## Run

From this folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py -3 -m uvicorn app.main:app --reload --port 8000
```

Open http://127.0.0.1:8000. The first launch creates `data/porter.db` and fills it with the desk team and six requests. Delete that file to see the same starting data again.

## Test

```powershell
py -3 -m pytest
```

## What a request holds

- Title
- Details
- Asked by
- Location
- Status: open or closed
- The day it was opened

A new request is open. From its page, the desk can mark it closed or reopen it. The desk team — Alex Morgan, Priya Shah, and Sam Okonkwo — is listed on the requests page. A request is not tied to one of them.

The product rules are in [docs/product.md](docs/product.md).
