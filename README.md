# DM bot

Sends a DM to one member, or to everyone with a role, when you ask it to. It does nothing else.

| Command | What it does |
|---|---|
| `/dm user` | Pick a member, write the message, check the preview, press Send |
| `/dm role` | Same, for everyone with a role |
| `/dm stop` | Stops the send that's running |

## Setup

### 1. Create the bot in Discord

1. Open the [Discord Developer Portal](https://discord.com/developers/applications) and create a new application.
2. On the **Bot** page, turn on **Server Members Intent** and save.
3. On the same page, press **Reset Token** and copy the token. It works like a password: never share it or put it in these files.
4. On the **OAuth2** page, find the URL generator and tick `bot` and `applications.commands`. The bot needs no extra permissions. Open the generated link and add the bot to your server. You need Manage Server permission there.

### 2. Copy two IDs

In Discord, open User Settings > Advanced and turn on **Developer Mode**. Then:

- Right-click your server and choose **Copy Server ID**.
- Right-click your own name and choose **Copy User ID**.

### 3. Put the files on GitHub

Create a new **private** repository on [GitHub](https://github.com/new). Choose "uploading an existing file" and upload everything in this folder. The files must be at the top level, not inside a subfolder.

### 4. Host it on Railway

1. Sign in to [Railway](https://railway.com) with GitHub, create a project, and deploy from your new repository.
2. Open the service's **Variables** and add:

   | Name | Value |
   |---|---|
   | `DISCORD_TOKEN` | The bot token |
   | `GUILD_ID` | Your server ID |
   | `ALLOWED_USER_IDS` | Your user ID. Separate several with commas |

3. Right-click the project canvas, add a **Volume**, connect it to the service, and set the mount path to `/data`. Don't skip this: it stores the opt-out list, which is otherwise lost on every redeploy.
4. Deploy. The logs should say `Online as ...`.

Keep it to one replica, and leave app sleeping off, so the bot stays connected.

### 5. Try it

Use `/dm user` on yourself, then `/dm role` with a small test role. If `/dm` doesn't show up, restart Discord. People who use the bot need Manage Server permission **and** their ID in `ALLOWED_USER_IDS`.

## Optional settings

| Name | Default | Meaning |
|---|---|---|
| `DELAY_SECONDS` | `3` | Shortest pause between DMs. The real pause is up to 50% longer |
| `MAX_RECIPIENTS` | `100` | Largest role it will message |

## Staying out of trouble

Discord tells developers not to use bots to DM everyone in a server, and it can block a bot that opens too many DMs. The pause and limit lower that risk but don't remove it. The safest setup is a role members choose for themselves, such as "DM Updates".

## If something goes wrong

| Problem | Fix |
|---|---|
| Logs mention privileged intents | Turn on Server Members Intent (step 1) |
| Logs say `Missing setting` | Add that variable in Railway |
| Logs mention an improper token | Reset the token and update `DISCORD_TOKEN` |
| Logs mention missing access | Check `GUILD_ID`, and that the bot was added to that server |
| The bot says it stopped early because of a limit | Wait before sending again, and use smaller groups |
