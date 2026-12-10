# RAG App security model

## Accounts and document access

The upload endpoint and both query endpoints require an active account. Signed-in users share one document collection, so one account can retrieve content uploaded by another. Registration accepts passwords from 12 to 128 characters.

API clients can authenticate with a bearer token. The browser uses an HttpOnly, SameSite=Lax cookie. Both token types expire after one hour and are stored in PostgreSQL. Logout revokes the current token and also clears the browser cookie for browser sessions. See [the authentication implementation](app/core/auth.py) and [route protection](app/api/router.py).

## Browser requests and deployment

Browser login, logout, and RAG POST requests use `X-RAG-Session: 1`. A cross-origin form cannot set this header, and a cross-origin script must pass CORS preflight to send it with the session cookie. FastAPI enables credentialed CORS for the origins in `CORS_ORIGINS`.

Serve deployments over HTTPS with `AUTH_COOKIE_SECURE=true`, the default. If the frontend and API are deployed separately, keep them on the same site and add the frontend origin to `CORS_ORIGINS`. See [the README](README.md) for the local development configuration.

## Document data and credentials

During ingestion, Gemini receives extracted document text for embeddings. PostgreSQL stores the text chunks, embeddings, and source metadata. During a query, Gemini receives the question for embedding and receives the question and any retrieved excerpts in the generation prompt. Query responses can include source information from the shared collection. See [ingestion](app/services/ingestion.py) and [answer generation](app/services/generation.py).

`DATABASE_URL` and `GEMINI_API_KEY` are runtime settings. For local development, store their values in the ignored `.env` file. Use placeholders in [.env.example](.env.example).
