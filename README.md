# SenseCraftNote
web app compatible with SenseCraft eink display system to share messages

## Run

```sh
docker compose up -d --build
```

Then open http://<host>:8042 to send a message. Messages are stored in SQLite in the `sensecraftnote-data` Docker volume.

| Route | Purpose |
|---|---|
| `/` | Web UI: send a message (120 chars max) and see recent ones |
| `/admin` | Admin page: create, rename, change password of and delete users (needs `ADMIN_TOKEN`) |
| `/display` | 800×480 black-and-white page showing the latest message, for the e-ink canvas |
| `/api/latest` | Latest message in the ZenQuotes format plus date/time: `[{"q": message, "a": author, "date": "dd/mm/yy", "time": "hh:mm", "h": html}]` (local time, set by `TZ` in `docker-compose.yml`) |
| `POST /api/messages` | Send a message as JSON or form data: `{"text": "...", "author": "..."}` |

## Admin page

The admin page is disabled until you set an admin token. The quickest way is `./start.sh`: it creates `.env` with a
random `ADMIN_TOKEN` (shown once) if there isn't one yet, then builds and starts the container.

To do it by hand, create a `.env` file next to `docker-compose.yml` (it is git-ignored) and restart:

```sh
echo "ADMIN_TOKEN=$(openssl rand -hex 24)" > .env
docker compose up -d
```

Open `http://<host>:8042/admin` and sign in with that token. Passwords are stored as scrypt hashes.
Changing `ADMIN_TOKEN` signs out existing admin sessions.

## SenseCraft HMI setup

**Recommended (fits next to other widgets such as weather):** set up the message like a ZenQuotes quote.
Wherever the canvas element uses `https://zenquotes.io/api/today`, use `http://<host>:8042/api/latest` instead.
Fields are identical: `q` is the message, `a` the author. Size and place the element on the canvas like any other.

**Full screen:** point a web element at `http://<host>:8042/display` (an 800×480 page) and choose a refresh interval.

Note: if SenseCraft renders web content from its cloud rather than from the device, `<host>` must be reachable
from the internet (through a reverse proxy or tunnel, for example), not only from your LAN.

# Prompt for LLM

I have a 7 inch eink display running the sensecraft sytem (https://sensecraft.seeed.cc/hmi).
I would like to develop in this repository a web application to share short messages (120 characters) to be displayed on the screen.
The application should have a database to store the message.
The Web UI should have a text box to send the message. 
The application should be deployed through docker and exposed to port HTTP 8042.

The canvas shall display the latest message sent through the webui.

