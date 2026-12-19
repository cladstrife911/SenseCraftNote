# SenseCraftNote

Post short notes from your phone or computer and show them on a 7.5" e-ink display running
[SenseCraft HMI](https://sensecraft.seeed.cc/hmi).

SenseCraftNote is a small self-hosted web app. You type a message of up to 120 characters on a web page, and the
display shows the latest one, with its author, date and time, at its next refresh. It runs in Docker on port 8042.

- **Send messages** from a simple web page that also lists the 10 most recent ones. Users sign in with their own
  username and password, and each message is signed with the sender's username.
- **Show them on the canvas** next to your other widgets (weather, for example). `/api/latest` returns the latest
  message in the same JSON format as the ZenQuotes quote of the day, so you set it up the same way and resize it
  freely. A full-screen 800×480 page is also available.
- **Keep a history**: messages are stored in a SQLite database that survives restarts.
- **Manage users** from an admin page protected by a token: create, rename, change the password of and delete users.

# Hardware needed

I'm using this kit:
https://wiki.seeedstudio.com/trmnl_7inch5_diy_kit_main_page/

I printed this [minimal stand](https://www.printables.com/model/1720161-minimal-diy-trmnl-stand/files)

## Run

```sh
docker compose up -d --build
```

Then create users on the admin page (see below), and open http://<host>:8042 to sign in and send a message.
Messages and users are stored in SQLite in the `sensecraftnote-data` Docker volume.

| Route | Purpose |
|---|---|
| `/login` | Sign in as a user |
| `/` | Web UI (signed-in users): send a message (120 chars max) and see recent ones |
| `/admin` | Admin page: create, rename, change password of and delete users (needs `ADMIN_TOKEN`) |
| `/display` | 800×480 black-and-white page showing the latest message, for the e-ink canvas |
| `/api/latest` | Latest message in the ZenQuotes format plus date/time: `[{"q": message, "a": author, "date": "dd/mm/yy", "time": "hh:mm", "h": html}]` (local time, set by `TZ` in `docker-compose.yml`) |
| `/api/energy` | Electricity measurements relayed from [energy_hub](https://github.com/cladstrife911/energy_hub) (needs its token, see below) |
| `POST /api/messages` | Send a message as a user (HTTP Basic auth), JSON or form data: `{"text": "..."}` |

`/display` and `/api/latest` are public so the display can read them without signing in. To post from a script:

```sh
curl -u alice:her-password -H 'Content-Type: application/json' -d '{"text":"Back at 7"}' http://<host>:8042/api/messages
```

## Admin page

The admin page is disabled until you set an admin token. The quickest way is `./start.sh`: it creates `.env` with a
random `ADMIN_TOKEN` (shown once) if there isn't one yet, then builds and starts the container.

To do it by hand, create a `.env` file next to `docker-compose.yml` (it is git-ignored) and restart:

```sh
echo "ADMIN_TOKEN=$(openssl rand -hex 24)" > .env
docker compose up -d
```

Open `http://<host>:8042/admin` and sign in with that token. Passwords are stored as scrypt hashes.
Changing `ADMIN_TOKEN` signs out existing admin sessions. Changing a user's password or deleting the user signs
that user out.

## Energy data

SenseCraftNote can relay the electricity measurements of
[energy_hub](https://github.com/cladstrife911/energy_hub), so that the display gets them without exposing
energy_hub itself to the internet. Set its address in `.env`, then restart:

```sh
echo "ENERGY_HUB_URL=http://<energy_hub host>:8080" >> .env
docker compose up -d --build
```

On the SenseCraft canvas, add a second external API:

- URL: `https://<your domain>/api/energy`
- Headers: `{"Authorization": "Bearer <SENSECRAFT_TOKEN of energy_hub>"}`

The fields are described in the energy_hub README. energy_hub checks the token, which is not stored here:
**`SENSECRAFT_TOKEN` must be set in energy_hub**, otherwise it accepts any token. `/api/energy` is disabled
(404) when `ENERGY_HUB_URL` is empty, and returns 502 when energy_hub cannot be reached.

## Tests

The `tests/` folder holds the test material:

| File | Purpose |
|---|---|
| `test_*.py`, `conftest.py` | pytest suite: messages, display API, date/time, user sign-in, admin page. Each test uses its own temporary database. |
| `run_tests.sh` | Builds the image and runs the suite inside Docker, so no local Python setup is needed. Extra arguments go to pytest, e.g. `tests/run_tests.sh -k admin`. |
| `smoke_test.sh` | Read-only checks against a running instance: `tests/smoke_test.sh [http://host:8042]`. Sends no messages. |
| `requirements.txt` | To run the suite without Docker: `pip install -r tests/requirements.txt && pytest tests` |

## SenseCraft HMI setup

**Recommended (fits next to other widgets such as weather):** set up the message like a ZenQuotes quote.
Wherever the canvas element uses `https://zenquotes.io/api/today`, use `http://<host>:8042/api/latest` instead.
Fields are identical: `q` is the message, `a` the author. Size and place the element on the canvas like any other.

**Full screen:** point a web element at `http://<host>:8042/display` (an 800×480 page) and choose a refresh interval.

Note: if SenseCraft renders web content from its cloud rather than from the device, `<host>` must be reachable
from the internet (through a reverse proxy or tunnel, for example), not only from your LAN.

# Initial prompt for LLM

I have a 7 inch eink display running the sensecraft sytem (https://sensecraft.seeed.cc/hmi).
I would like to develop in this repository a web application to share short messages (120 characters) to be displayed on the screen.
The application should have a database to store the message.
The Web UI should have a text box to send the message. 
The application should be deployed through docker and exposed to port HTTP 8042.

The canvas shall display the latest message sent through the webui.

## Follow-up prompts

The prompts given to the LLM after the initial one above, in order. The LLM was Claude Opus 5.5
(model ID `claude-opus-5-5`) by Anthropic, used through Claude Code.

1. can you read the README to find your instruction?
2. commit this first version
3. on my canva I currently have weather information, will it be possible to resize the message when configuring the canvas?
4. I have an example with https://zenquotes.io/api/today that displays a quote from the day and the author
5. can you rename /api/today to /api/latest to better match the actual behavior to fetch the latest posted message?
6. can you add the date dd/mm/yy and the time hh:mm in the api result?
7. please commit
8. push it
9. now I would like to have an admin page, accessible with a ADMIN_TOKEN passed to docker. The admin page would allow me to create/delete/update users with associated password
10. what should I put in the .env?
11. can you add a bash script to creat .env and run the docker?
12. commit and push
13. Can you update the README "Prompt for LLM" to add the list of prompt I gave you?
14. can you add your name and version also?
15. can you add some KPI? number of token used and time required to generate and test the code?

## KPIs

Measured from the Claude Code session transcript (2 Dec 2026), from prompt 1 up to prompt 15.

Metrics below obtained to reach tag 1.0 of the application.

| Metric | Value |
|---|---|
| Prompts | 15 (1 initial + 14 follow-ups) |
| Model API calls | 40 |
| Output tokens (code and answers written) | 28,633 |
| Input tokens, new | 91,000 (104 uncached + 90,891 written to cache) |
| Input tokens, re-read from cache | 2,546,558 |
| Total tokens | 2,666,186 |
| Active time (Claude generating, building and testing) | 7 min 30 s |
| Elapsed time (first to last prompt) | 1 h 05 min |

Input tokens are high because each model call re-sends the whole conversation, mostly served from the prompt cache.
Active time includes Docker image builds and the tests run against the container. The longest steps were the
first version (1 min 51 s), the admin page (1 min 16 s) and the ZenQuotes-style endpoint (1 min 11 s).

