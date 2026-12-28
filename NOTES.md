# NOTES

## Learning loop (what the app actually does with what people say)

- Every chat turn is stored per user in `messages` (user_id + role + text). That has always been on.
- Memory: durable facts and preferences live in `memories`, one row per fact per user. They are written by
  the `remember` tool, by auto-capture of statements about the user, and by the learning pass
  (`_learn_turn`) which reads one exchange at most every few minutes and keeps 0-2 facts.
- Recall: every turn loads up to 60 facts for that user, the ones matching the message first, then the newest.
- Isolation: every memory, task, note, reminder and app-data call is scoped by the authenticated user id
  (`x-nk`); another id gets 403. Verified against 7 endpoints.

## Consent

- `GET /learn/state` and `POST /learn/consent` hold two switches per user:
  - `learning` (default on): may the app learn facts about me to answer me better. Off = no new facts.
  - `share` (default **off**): may my words be used beyond my own replies, i.e. to improve the assistant for
    other people. Nothing cross-user happens today; this flag is the gate that any future training must check.
- No training on anyone's conversations happens without `share` on, and no training is happening at all yet.

## Later: a small model on Egyptian Arabic

Training a model from scratch needs paid GPUs. A small fine-tune on his own consented conversations is
feasible later on Colab (free GPU) as a LoRA on a small open model, with the data exported from `messages`
only for users whose `share` flag is on. Not started, and not needed for the in-app loop above.

## Published apps

- Apps are single-file HTML stored as `notes` rows (kind=project, title=publish:<slug>) and served at `/a/<slug>`.
- Each app gets a data token and a small injected client (`HH.get/set/del/ls`) that talks to
  `/a/<slug>/data`, backed by `notes` rows (kind=appdata, user_id=app:<slug>). The client is injected in
  `<head>` so the app's own script can read its data on load; that was the bug that made apps come back empty
  after a refresh.
- The data endpoints accept only the app's own token, so one app cannot read another app's data.
