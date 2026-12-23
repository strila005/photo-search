"""macOS dialogs."""

import subprocess
from common import T


def osa(script, *args):
    r = subprocess.run(["osascript", "-e", script, *args], capture_output=True, text=True)
    return r.stdout.rstrip("\n") if r.returncode == 0 else None


def pick_folder():
    return osa("on run a\nactivate\nreturn POSIX path of (choose folder with prompt (item 1 of a))\nend run", T["pick_add"])


def ask(text, yes):
    return (
        osa(
            "on run a\nactivate\nreturn button returned of (display dialog (item 1 of a) with title (item 2 of a) buttons {item 3 of a, item 4 of a} default button 2 cancel button 1)\nend run",
            text,
            T["app"],
            T["cancel"],
            yes,
        )
        == yes
    )


def tell(text):
    osa(
        "on run a\nactivate\ndisplay dialog (item 1 of a) with title (item 2 of a) buttons {item 3 of a} default button 1\nend run",
        text,
        T["app"],
        T["ok"],
    )


def choose(items):
    return osa(
        'on run a\nactivate\nset r to choose from list (items 5 thru -1 of a) with title (item 1 of a) with prompt (item 2 of a) OK button name (item 3 of a) cancel button name (item 4 of a)\nif r is false then return ""\nreturn item 1 of r\nend run',
        T["app"],
        T["pick_remove"],
        T["next"],
        T["cancel"],
        *items
    )
