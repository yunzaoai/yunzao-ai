---
name: yunzao-ai
description: Generate images and videos through the Yunzao API (yunzao.qzz.io). Use when the user wants to create, draw, or generate an image or video, text-to-image, image-to-video, reference-image generation, or mentions Yunzao, banana, seedream, seedance, gpt-image, wan, or grok-imagine. Handles API key storage, task submission, polling, and downloading results.
---

# Yunzao Media

Generate images and videos with the Yunzao API. All work is done by one dependency-free script, `scripts/yunzao.py`. Use only that script. Do not write your own HTTP calls.

Run the script with `python` (or `python3` if `python` is missing). Paths below are relative to this skill's folder.

## 1. API key (do this first)

The script reads the key from env `YUNZAO_API_KEY`, then from `~/.yunzao/config.json`.

- If the script prints `NO_API_KEY`, ask the user for their Yunzao API key once.
- When the user sends a key in the chat (usually starts with `sk-`), save it immediately and do not ask again:
  `python scripts/yunzao.py set-key <KEY>`
- Never print the full key back. Refer to it as "your key".
- If a request returns 401 or 403, the key is wrong. Ask the user for a new one and save it again.
- Keys are created and topped up in the user's Yunzao account. HTTP 402 means insufficient balance. Tell the user to top up.

## 2. Pick a model

Run `python scripts/yunzao.py models` first. It returns the models this key can use right now (live from the server), split into `image`, `video` and `unclassified`. Each model entry carries its allowed parameters (`resolution`, `ratio`, `duration`, `mode_type`, `max_images`, and so on). Treat this output as the source of truth for which models exist and which values they accept. The parameter table is fetched from the server each time, so it stays current without reinstalling this skill. If an entry has `"verified": false`, its parameters were not individually checked; if the server rejects a value, report the error and do not retry with guessed values.

Models under `unclassified` are new or unknown: their type and parameters are not documented here. Tell the user, and ask which kind it is before using one. Never guess parameters from memory. If the user does not name a model, use the defaults below and say which one you used.

- Image default: `banana-2.1`
- Video default: `seedance-2.0`

Do not pass a parameter value that is not listed for the chosen model.

## 3. Generate an image

```
python scripts/yunzao.py image --model banana-2.1 --prompt "..." --resolution 2k --ratio 16:9 --out ./yunzao_output
```

- `--resolution`: `1k`, `2k`, `4k`.
- `--ratio`: for example `1:1`, `16:9`, `9:16`, `3:4`, `4:3`.
- Reference images: repeat `--image <URL>`, up to 14.

## 4. Generate a video

```
python scripts/yunzao.py video --model seedance-2.0 --prompt "..." --mode-type text2video --duration 5 --resolution 720p --ratio 16:9 --out ./yunzao_output
```

- `--mode-type`:
  - `text2video`: text only.
  - `mixed2video`: mixed material. Add `--image`, `--video`, `--audio` (each repeatable) as needed.
  - `frames2video`: first and last frame. Needs exactly 2 `--image` URLs.
- `--duration`: 4 to 15 seconds.
- Limits: up to 9 images, 3 videos, 3 audios.

## Balance and usage

These two commands are read-only and do not spend balance. They need a valid key.

```
python scripts/yunzao.py balance
python scripts/yunzao.py usage
python scripts/yunzao.py usage --start-date 2026-12-01 --end-date 2026-12-12
```

- `balance` returns `total`, `used` and `remaining`, already computed by the script (it divides `total_usage` by 100). Show it as `remaining / total`, for example `4.40 / 5.00`. Never add a currency symbol or a currency name such as dollars or yuan: the site decides the currency, and the `usd` in raw field names is only the API's naming. Do not recompute it yourself. The raw server fields are under `raw`.
- `soft_limit_usd` and `hard_limit_usd` are often the same number. That is normal, not an error. Do not present them as two different amounts.
- If `remaining` is missing, show `note` and the raw fields, and do not guess.
- `usage` returns the server's raw cumulative usage for the period (`total_usage`, in hundredths of the quota unit; no currency implied). Default period: 2023-01-01 through tomorrow.
- Run `balance` when the user asks about quota, and after an HTTP 402 error.
- Do not run these before every generation. Only run them when asked or after a balance error.

## 5. Waiting and results

- The script submits the task, polls until it finishes, then downloads the file to `--out`. Progress goes to stderr. The final result is JSON on stdout.
- Images usually take under a minute. Videos can take several minutes. Tell the user the task is running. Do not abandon it early.
- Status values: `queued`, `in_progress`, `completed`, `failed`.
- On success, report the local `file` path and the `url`. Show images to the user when the client can display them.
- On `failed`, report `error_code` and `error_message` exactly. Do not retry silently. Retry only if the user agrees. Each attempt may cost balance.
- If the script times out, it prints a `wait` command that resumes the same task. Run it. Do not submit a new task.
- To avoid blocking, use `--no-wait` to get a `task_id`, and later `python scripts/yunzao.py wait <task_id> --kind image|video`.
- To check once without downloading: `python scripts/yunzao.py status <task_id> --kind image|video`.

## 6. Rules

- Reference images, videos, and audios must be public `http(s)` URLs. Local files are not supported. If the user only has a local file, tell them it must be uploaded to a public URL first, then ask for the URL.
- Result links are Yunzao links. Call them Yunzao links. Never speculate about upstream providers.
- Result links may expire. Always download, and tell the user where the file was saved.
- If you see a `NETWORK` error, network access may be blocked by the sandbox. Ask the user to approve network access for `yunzao.qzz.io` and run it again.
- Use the user's prompt as written. Only improve or translate it if the user asks.
- Before submitting several tasks at once (batches, multiple variants), confirm the count with the user, since every task spends balance.
