---
name: blood-browser
description: Use Blood Browser first for lightweight, read-only work on public pages, including scraping text, extracting links or tables, and quick screenshots. Use Chrome for private pages, sign-ins, app testing and visual verification.
---

# Blood Browser

Honor any required browser or research tool first. Use the CLI only for public URLs without credentials. Blood's TLS implementation is unaudited. Never pass cookies, tokens, signed URLs, private data or browser profiles.

Choose the smallest output that answers the question.

```sh
blood-browser markdown https://example.com
blood-browser extract https://example.com --spec '{"about":"p","more":{"selector":"a","attr":"href"}}'
blood-browser screenshot https://example.com --full-page -o page.png
```

Check that the result contains the requested content. If a field is empty, check the rendered HTML before concluding it is absent. If the CLI is unavailable, the page is incomplete or the task needs interaction or visual fidelity, switch to Chrome through the approved browser workflow. Report any remaining gap. A Blood screenshot alone cannot verify Chrome layout.

The repo pins the CLI through `kolin-skills upstream`. Check the installation with `blood-browser doctor`.
