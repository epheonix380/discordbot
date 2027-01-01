# Discord Bot

A Discord bot built with discord.py, using Django for its database models.

| Command | What it does |
|---|---|
| `,help [command]` | List the commands, or explain one |
| `,time` | Show, save and convert time zones |
| `,nsfw` | Reply to a message to hide it behind a spoiler |
| `,choose` / `,choices` | Pick randomly from a list, or save a list |
| `,remind` | Remind you or someone else later |
| `,activity`, `,summary` | Server and member activity |
| `,subscribe <steam app id>` | Post when a Steam game updates |
| `,play`, `,spotify unlink` | Play Spotify in a voice channel (Premium only) |
| `,admin` | Set the NSFW and Guess the Hero channels (needs Manage Server) |
| `/ping` | Ping everyone in a voice channel |
| `/hero`, `/guess` | Guess the Hero (Dota 2) |

It also checks posted images for NSFW content and converts times people mention.

## Setup

You need [Docker](https://docs.docker.com/get-docker/) and your own test bot.
Don't use the live bot's token: two copies of one bot both answer every message.

**1. Create a test bot**

1. In the [Discord developer portal](https://discord.com/developers/applications),
   create an application and open its **Bot** page.
2. Turn on **Message Content Intent**, then reset the token and copy it.
3. Under **OAuth2 > URL Generator**, tick `bot` and `applications.commands`, and
   give it these permissions: View Channels, Send Messages, Manage Messages,
   Read Message History, Attach Files, Add Reactions, Create Public Threads,
   Send Messages in Threads, Connect and Speak.
4. Open the generated link to add it to a server you use for testing.

**2. Run it**

```bash
git clone https://github.com/epheonix380/discordbot.git
cd discordbot
cp .env.example .env      # then paste your token after TOKEN=
docker compose up --build
```

The first build takes several minutes because it compiles librespot for `,play`.
Once the log says `Ready!`, send `,help` in your server.

The bot uses a sqlite database inside the container, so there is no database to
set up. It is reset whenever the container is recreated.

### Running without Docker

This is quicker to iterate on. It needs Python 3.13, the Postgres client headers
(`libpq-dev` on Debian and Ubuntu) and a C compiler. `,play` also needs `ffmpeg`
and `librespot`.

```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python manage.py migrate
python main.py
```

## Checks

CI runs these on every pull request, and also builds the Docker image:

```bash
ruff check .
mypy .
python manage.py test
python scripts/smoke_test.py   # starts the bot without connecting to Discord
```

## Project layout

| Path | Contents |
|---|---|
| `main.py` | Startup, command routing and scheduled jobs |
| `commands/` | One module per command |
| `helpers/` | Database access and shared utilities |
| `music/` | Spotify playback |
| `automod/`, `nudity/` | NSFW image detection |
| `storage/` | Django models, migrations and tests |
| `backend/` | Django settings |
| `deploy/` | Production systemd units, watchdog and monitor |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Production

Merging to `production` does not deploy. On the server:

```bash
cd /root/discordbot && git pull && docker compose build && docker compose up -d
```

[CLAUDE.md](CLAUDE.md) covers running and troubleshooting the live bot.
[docs/](docs/) has the history behind the deployment and the Spotify feature.

## License

[MIT](LICENSE)
