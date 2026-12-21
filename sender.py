"""Sending logic and the opt-out list. No slash commands here, so it can be tested offline."""

import asyncio
import random
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

import discord

# This person can't be reached (DMs closed, bot blocked, or they left). Skip and carry on.
UNREACHABLE_CODES = {50007, 50278}
# Discord is telling the bot itself to stop DMing. Stop the whole job.
STOP_CODES = {20026, 40003}
MAX_ERRORS_IN_A_ROW = 3


class OptOuts:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS optouts (user_id INTEGER PRIMARY KEY)")
        self.db.commit()

    def add(self, user_id):
        self.db.execute("INSERT OR IGNORE INTO optouts VALUES (?)", (user_id,))
        self.db.commit()

    def remove(self, user_id):
        self.db.execute("DELETE FROM optouts WHERE user_id = ?", (user_id,))
        self.db.commit()

    def __contains__(self, user_id):
        row = self.db.execute("SELECT 1 FROM optouts WHERE user_id = ?", (user_id,)).fetchone()
        return row is not None


@dataclass
class Report:
    total: int
    sent: list = field(default_factory=list)
    unreachable: list = field(default_factory=list)
    opted_out: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    stopped: str = ""

    @property
    def not_attempted(self):
        done = len(self.sent) + len(self.unreachable) + len(self.opted_out) + len(self.errors)
        return self.total - done

    def text(self):
        lines = [
            f"**Stopped early:** {self.stopped}" if self.stopped else "**Finished.**",
            f"Sent: {len(self.sent)} of {self.total}",
        ]
        for label, people in (
            ("Couldn't be reached (DMs closed, bot blocked, or left)", self.unreachable),
            ("Opted out", self.opted_out),
            ("Failed with an error", self.errors),
        ):
            if people:
                names = ", ".join(str(p) for p in people[:15])
                more = f" and {len(people) - 15} more" if len(people) > 15 else ""
                lines.append(f"{label}: {len(people)} ({names}{more})")
        if self.not_attempted:
            lines.append(f"Not attempted: {self.not_attempted}")
        return discord.utils.escape_mentions("\n".join(lines))[:1990]


async def send_all(members, content, optouts, stop, delay, make_view=lambda: None):
    """DM each member in turn, pausing between them. Set the `stop` event to end early."""
    report = Report(total=len(members))
    errors_in_a_row = 0

    for index, member in enumerate(members):
        if stop.is_set():
            report.stopped = "you asked it to stop."
            break
        # Checked again here because someone may opt out while the job is running.
        if member.id in optouts:
            report.opted_out.append(member)
            continue

        try:
            await member.send(
                content,
                view=make_view(),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            report.sent.append(member)
            errors_in_a_row = 0
        except discord.HTTPException as error:
            if error.code in UNREACHABLE_CODES:
                report.unreachable.append(member)
                errors_in_a_row = 0
            else:
                print(f"DM to {member.id} failed: {error.status} / {error.code}", flush=True)
                report.errors.append(member)
                errors_in_a_row += 1
                if error.code in STOP_CODES:
                    report.stopped = "Discord is limiting this bot's DMs. Wait before trying again."
                    break
        except Exception as error:
            print(f"DM to {member.id} failed: {type(error).__name__}", flush=True)
            report.errors.append(member)
            errors_in_a_row += 1

        if errors_in_a_row >= MAX_ERRORS_IN_A_ROW:
            report.stopped = f"{MAX_ERRORS_IN_A_ROW} errors in a row. Check the host's logs."
            break

        if index < len(members) - 1:
            try:
                await asyncio.wait_for(stop.wait(), timeout=delay * random.uniform(1, 1.5))
            except asyncio.TimeoutError:
                pass

    return report
