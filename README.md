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
| `/display` | 800×480 black-and-white page showing the latest message, for the e-ink canvas |
| `/api/latest` | Latest message as JSON (`text`, `author`, `created_at`) |
| `POST /api/messages` | Send a message as JSON or form data: `{"text": "...", "author": "..."}` |

## SenseCraft HMI setup

In the SenseCraft HMI canvas editor, add a **Web** element (or set the whole page to a web page). Point it at
`http://<host>:8042/display` and choose a refresh interval. If you prefer to build the layout yourself,
use a data element that reads `/api/latest` and shows its `text` field.

Note: if SenseCraft renders web content from its cloud rather than from the device, `<host>` must be reachable
from the internet (through a reverse proxy or tunnel, for example), not only from your LAN.

# Prompt for LLM

I have a 7 inch eink display running the sensecraft sytem (https://sensecraft.seeed.cc/hmi).
I would like to develop in this repository a web application to share short messages (120 characters) to be displayed on the screen.
The application should have a database to store the message.
The Web UI should have a text box to send the message. 
The application should be deployed through docker and exposed to port HTTP 8042.

The canvas shall display the latest message sent through the webui.

