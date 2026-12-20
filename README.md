# HanHub

A free, general-purpose Egyptian-Arabic AI assistant (FastAPI + a multi-provider model pool with graceful fallback, so it never answers with "server busy"). Chat history is kept in each visitor's own browser and synced per account, so visitors never see each other's chats.

## Features
- Chat with text, voice notes (speech-to-text + waveform player), images and files (PDF/text reading)
- 30+ modes for everyday life: study, writing, decisions, budget, travel, recipes, habits, interview prep, exam plans, stories, language teacher, research with sources, and more
- Reminders with push notifications (Cloudflare Worker cron)
- Prayer times for Cairo from a live trusted source, cited under the reply
- Grounded answers for religious texts, medical info and links, with a deterministic sources footer
- Notes, checklists and a projects board synced across devices (Supabase)
- Share any chat as a read-only public link
- Email connectors: self-service OAuth (Gmail, Microsoft) + an encrypted write-only vault for any IMAP account, with per-send one-time approval enforced server-side
- Daily challenges, activity streak, chat search, pinned messages, reactions, night mode, PWA install
- Deployed free on Vercel Hobby. All keys live only in host env vars.

## Run locally
    pip install -r requirements.txt
    export GEMINI_API_KEY=your_key   # or put it in key.txt (never commit it)
    uvicorn server:app --port 8000

## Deploy
Set the provider keys as environment variables on the host (see `connectors.sql` for the Supabase schema). Never commit keys.
- Mailbox security: connecting an account returns a one-time key; the server stores only its SHA-256 hash and every mailbox call (read, list, disconnect) must present that key. There is no user_id-based access to a mailbox.
- Mailbox endpoints: `POST /connect/accounts` lists the accounts whose keys you hold, `GET /mail/messages?account_id=…&mail_key=…` reads one, `POST /connect/disconnect` takes the same pair. `/connect/list` is retired (410).

<!-- deploy nudge: environment variable refresh -->
