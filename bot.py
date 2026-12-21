"""A Discord bot with one job: DM a member, or everyone with a role, when you ask it to."""

import asyncio
import os
import sys

import discord
from discord import app_commands

from sender import OptOuts, send_all


def setting(name, default=None):
    value = os.environ.get(name, "").strip() or default
    if value is None:
        sys.exit(f"Missing setting: {name}. Add it to your host's variables and redeploy.")
    return value


try:
    TOKEN = setting("DISCORD_TOKEN")
    GUILD = discord.Object(id=int(setting("GUILD_ID")))
    ALLOWED = {int(x) for x in setting("ALLOWED_USER_IDS").split(",") if x.strip()}
    DELAY = max(1.0, float(setting("DELAY_SECONDS", "3")))
    MAX_RECIPIENTS = int(setting("MAX_RECIPIENTS", "100"))
except ValueError as error:
    sys.exit(f"A setting that should be a number isn't one: {error}")

DATA_DIR = os.environ.get("DATA_DIR") or os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") or "data"
optouts = OptOuts(os.path.join(DATA_DIR, "optouts.db"))


class OptOutView(discord.ui.View):
    """Buttons under every DM. The fixed custom_ids keep them working after a restart."""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Stop these DMs", custom_id="dmbot:optout")
    async def opt_out(self, interaction, button):
        optouts.add(interaction.user.id)
        await interaction.response.send_message("Done. You won't get any more DMs from this bot.")

    @discord.ui.button(label="Allow again", custom_id="dmbot:optin")
    async def opt_in(self, interaction, button):
        optouts.remove(interaction.user.id)
        await interaction.response.send_message("Done. This bot can DM you again.")


class Bot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.stop_job = asyncio.Event()
        self.busy = False

    async def setup_hook(self):
        self.add_view(OptOutView())
        self.tree.add_command(dm, guild=GUILD)
        await self.tree.sync(guild=GUILD)

    async def on_ready(self):
        print(f"Online as {self.user}", flush=True)


bot = Bot()


async def deliver_report(interaction, text):
    try:
        await interaction.followup.send(text, ephemeral=True)
    except discord.HTTPException:
        # Discord only accepts replies for 15 minutes, so long jobs report by DM.
        try:
            await interaction.user.send(text)
        except discord.HTTPException:
            print(text, flush=True)


class ConfirmView(discord.ui.View):
    def __init__(self, members, content):
        super().__init__(timeout=600)
        self.members = members
        self.content = content

    @discord.ui.button(label="Send", style=discord.ButtonStyle.green)
    async def confirm(self, interaction, button):
        if bot.busy:
            await interaction.response.send_message(
                "Another send is still running. Use `/dm stop` or wait.", ephemeral=True
            )
            return
        bot.busy = True
        bot.stop_job.clear()
        self.stop()
        try:
            await interaction.response.edit_message(
                content=f"Sending to {len(self.members)}. Use `/dm stop` to cancel.",
                embed=None,
                view=None,
            )
            report = await send_all(
                self.members, self.content, optouts, bot.stop_job, DELAY, OptOutView
            )
        finally:
            bot.busy = False
        await deliver_report(interaction, report.text())

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.grey)
    async def cancel(self, interaction, button):
        self.stop()
        await interaction.response.edit_message(
            content="Cancelled. Nothing was sent.", embed=None, view=None
        )


class MessageForm(discord.ui.Modal, title="Write your DM"):
    message = discord.ui.TextInput(
        label="Message", style=discord.TextStyle.paragraph, max_length=1800
    )

    def __init__(self, target, members):
        super().__init__()
        self.target = target
        self.members = members

    async def on_submit(self, interaction):
        content = f"{self.message.value}\n\n-# Sent by the staff of {interaction.guild.name}"
        count = len(self.members)
        await interaction.response.send_message(
            f"**To:** {self.target.mention}, {count} {'person' if count == 1 else 'people'}. "
            "Send this?",
            embed=discord.Embed(description=content),
            view=ConfirmView(self.members, content),
            ephemeral=True,
        )


class DmCommands(app_commands.Group):
    async def interaction_check(self, interaction):
        if interaction.user.id in ALLOWED:
            return True
        await interaction.response.send_message("You can't use this bot.", ephemeral=True)
        return False


dm = DmCommands(
    name="dm",
    description="Send DMs",
    guild_only=True,
    default_permissions=discord.Permissions(manage_guild=True),
)


@dm.command(name="user", description="DM one member")
async def dm_user(interaction: discord.Interaction, member: discord.Member):
    if member.bot:
        problem = "Bots can't receive DMs from other bots."
    elif member.id in optouts:
        problem = "That person has opted out of DMs from this bot."
    else:
        await interaction.response.send_modal(MessageForm(member, [member]))
        return
    await interaction.response.send_message(problem, ephemeral=True)


@dm.command(name="role", description="DM everyone who has a role")
async def dm_role(interaction: discord.Interaction, role: discord.Role):
    if not interaction.guild.chunked:
        await interaction.response.send_message(
            "Still loading the member list. Try again in a minute.", ephemeral=True
        )
        return
    members = [m for m in role.members if not m.bot and m.id not in optouts]
    if not members:
        problem = "Nobody with that role can be messaged."
    elif len(members) > MAX_RECIPIENTS:
        problem = (
            f"That's {len(members)} people and the limit is {MAX_RECIPIENTS}. "
            "Large sends can get the bot blocked from DMing. Use a smaller role, "
            "or change MAX_RECIPIENTS on your host."
        )
    else:
        await interaction.response.send_modal(MessageForm(role, members))
        return
    await interaction.response.send_message(problem, ephemeral=True)


@dm.command(name="stop", description="Stop the send that's running")
async def dm_stop(interaction: discord.Interaction):
    if bot.busy:
        bot.stop_job.set()
    await interaction.response.send_message(
        "Stopping." if bot.busy else "Nothing is being sent.", ephemeral=True
    )


if __name__ == "__main__":
    bot.run(TOKEN)
