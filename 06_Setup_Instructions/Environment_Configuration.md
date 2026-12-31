# Environment configuration

Copy `01_Source_Code/Backend/.env.example` to `01_Source_Code/Backend/.env`. Never commit `.env`; this repository is public.

## Variables

Everything is optional locally. [`.env.example`](../01_Source_Code/Backend/.env.example) lists every variable, and a test fails if one is missing from it.

| Variable | Effect |
| --- | --- |
| `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` | Required for production: a long random secret, `DJANGO_DEBUG=false`, and your domain. Debug defaults to off on Vercel. |
| `DATABASE_URL` | Neon or any PostgreSQL (use the pooled string for serverless). Empty means SQLite. |
| `GEMINI_API_KEY` | Intake, embeddings, photo comparison and server-side speech use Gemini (`gemini-2.5-flash`, `gemini-embedding-001`). Run `python manage.py embed_history` once after adding it. |
| `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL` | Any OpenAI-compatible provider (Groq, OpenRouter, ...) with `LLM_PROVIDER=openai_compatible`. |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | Export traces to Langfuse Cloud as public traces (`LANGFUSE_PUBLIC_TRACES=true`). The project is found automatically; `LANGFUSE_PROJECT_ID` is optional. |
| `CLOUDINARY_URL` (or the three `CLOUDINARY_*` parts) | Photos are stored on Cloudinary. Without it they are kept in the database. |
| `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | Send e-mail notifications and e-mail codes. Without a host, notifications are recorded as simulated. |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` | Send WhatsApp notifications. Without them they are recorded as "simulated". |
| `NIVARAN_OTP_MODE` | `auto` (default) sends the code when SMS or mail is configured and shows it, labelled as a demo code, when not; `demo` always shows it. |
| `TWILIO_SMS_FROM` | A Twilio number or messaging service for one-time codes by SMS (uses the same account SID and token as WhatsApp). |
| `NIVARAN_ALLOW_ANONYMOUS` | `false` by default: only confirmed citizens file. `true` lets visitors file; meant for scripts and automated tests only, since it removes the traceability the accounts give. |
| `NIVARAN_THROTTLE_REVEAL` | How many contact reveals an officer may make per hour (default `60/hour`). |
| `NIVARAN_CONFIDENCE_THRESHOLD` | Below this the Policy Agent sends the case to a human (default 0.70). |
| `NIVARAN_WEBHOOK_URL` | Work orders are POSTed here (n8n, webhook.site). Empty means they are recorded locally as `MOCK_DISPATCHED`. |
| `NIVARAN_PUBLIC_TRACE_TEXT=0` | Remove complaint text from every public trace. |
| `NIVARAN_CONTACT_RETENTION_DAYS` | Days contact details are kept after a complaint closes (default 90). |
| `NIVARAN_HTTPS` | Production cookies are HTTPS-only. `false` is only for trying the container on `http://localhost` (the compose file sets it); remove it on a real domain. |
| `NIVARAN_TRUST_PROXY` | `true` when a trusted proxy sets `X-Forwarded-For`, so rate limits count the real visitor. |
| `NIVARAN_DEMO_MODE` | `false` removes the "synthetic data" notes in a real deployment. |
| `NIVARAN_DEMO_QUICK_LOGIN` | Enables passwordless landing-page sign-in to synthetic department officers only while demo mode is on. Defaults to the value of `DJANGO_DEBUG`; never enable with real data. |
| `NIVARAN_OFFICER_KEY` | Optional service key for scripts and evaluators (`X-Officer-Key`); it also lets them file. `demo-officer` when `DJANGO_DEBUG=true`, off otherwise. |
| `CRON_SECRET` | Secret for the scheduled deadline sweep. Empty means `/api/cron/sla/` refuses every call. |

With no model key the app falls back to a deterministic rules engine (nearest-neighbour vote over the history plus a
Marathi/Hindi/English lexicon). If a configured model errors or times out, the same fallback is used for that request
and the trace says so.

