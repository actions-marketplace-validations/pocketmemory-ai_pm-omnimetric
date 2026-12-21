"""omnimetric mcp-config [claude-desktop|cursor|vscode|claude-code]

Prints a ready-to-paste MCP setting for this installation (full paths filled in) and where the
app keeps its settings file. It never edits any settings file.
"""
import json
import os
import shutil
import sys
import sysconfig

NAME = "pm-omnimetric"
TARGETS = ("claude-desktop", "cursor", "vscode", "claude-code")
UVX = ["uvx", "--python", "3.12", "--from", "pm-omnimetric[mcp]", "omnimetric-mcp"]


def _p(path):
    return path.replace("\\", "/") if os.name == "nt" else path


def server_command():
    """(command, args) that start the MCP server of this installation."""
    exe = "omnimetric-mcp" + (".exe" if os.name == "nt" else "")
    dirs = [os.path.dirname(sys.executable), sysconfig.get_path("scripts")]
    try:
        dirs.append(sysconfig.get_path("scripts", f"{os.name}_user"))
    except KeyError:
        pass
    for d in dirs:
        if d and os.path.isfile(os.path.join(d, exe)):
            return _p(os.path.join(d, exe)), []
    found = shutil.which("omnimetric-mcp")
    if found:
        return _p(found), []
    return _p(sys.executable), ["-m", "omnimetric.mcp_server"]


def _settings_files(target):
    home = os.path.expanduser("~")
    if target == "claude-desktop":
        if sys.platform == "win32":
            out = [os.path.join(os.environ.get("APPDATA", home), "Claude", "claude_desktop_config.json")]
            pk = os.path.join(os.environ.get("LOCALAPPDATA", home), "Packages")
            if os.path.isdir(pk):   # Claude installed from the Microsoft Store keeps its settings here
                out += [os.path.join(pk, d, "LocalCache", "Roaming", "Claude", "claude_desktop_config.json")
                        for d in os.listdir(pk) if d.startswith("Claude_")]
            return out, "Or open it from Claude Desktop: Settings > Developer > Edit Config."
        if sys.platform == "darwin":
            return [os.path.join(home, "Library", "Application Support", "Claude", "claude_desktop_config.json")], \
                "Or open it from Claude Desktop: Settings > Developer > Edit Config."
        return [], "Claude Desktop has no Linux version; use Claude Code, Cursor or VS Code."
    if target == "cursor":
        return [os.path.join(home, ".cursor", "mcp.json")], "For one project only, use .cursor/mcp.json in that project folder."
    if target == "vscode":
        return [os.path.join(".vscode", "mcp.json")], \
            "This file is in your project folder. For all projects, run the VS Code command \"MCP: Open User Configuration\"."
    return [], ""


def text(target):
    cmd, args = server_command()
    if target == "claude-code":
        line = "claude mcp add --scope user " + NAME + " -- " + " ".join(f'"{x}"' if " " in x else x for x in [cmd] + args)
        return ("Run this once in a terminal (Claude Code):\n\n  " + line + "\n\n"
                "Then check with:  claude mcp list   (or type /mcp inside Claude Code)\n")
    entry = {"command": cmd, "args": args} if args else {"command": cmd}
    if target == "vscode":
        conf = {"servers": {NAME: dict({"type": "stdio"}, **entry)}}
        key = "servers"
    else:
        conf = {"mcpServers": {NAME: entry}}
        key = "mcpServers"
    files, note = _settings_files(target)
    s = f"Paste this into the settings file ({target}):\n\n" + json.dumps(conf, indent=2) + "\n\n"
    s += f"If the file already has \"{key}\", add only the \"{NAME}\" entry inside it.\n"
    files = [f for f in files if os.path.isfile(f)] or files[:1]   # show the file in use; else where to create it
    for f in files:
        s += f"Settings file: {f}" + ("   (exists)" if os.path.isfile(f) else "   (not there yet - create it)") + "\n"
    if note:
        s += note + "\n"
    s += "Restart the app after saving.\n"
    return s


def main(argv=None):
    av = list(sys.argv[1:] if argv is None else argv)
    if any(x in ("-h", "--help") for x in av) or len(av) > 1 or (av and av[0] not in TARGETS):
        print("usage: omnimetric mcp-config [" + "|".join(TARGETS) + "]\n\n"
              "Prints a ready-to-paste MCP setting with the full path of this installation, and where the\n"
              "app keeps its settings. Nothing is changed on your computer.")
        return 0 if any(x in ("-h", "--help") for x in av) else 2
    try:
        import mcp  # noqa: F401
    except ImportError:
        print('The MCP part is not installed. Run:  pip install "pm-omnimetric[mcp]"   then run this command again.')
        return 2
    for i, t in enumerate(av or TARGETS):
        if i:
            print("-" * 60)
        print(text(t))
    cmd, args = server_command()
    print("Test the connection first:  " + " ".join([cmd] + args) + " --selftest")
    print("With uv installed, a setting without any path also works: "
          + json.dumps({"command": UVX[0], "args": UVX[1:]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
