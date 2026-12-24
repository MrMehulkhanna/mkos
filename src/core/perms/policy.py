"""
Risk classification and structured validation for model-proposed commands.

Three tiers:
  auto      — runs immediately (strictly validated allowlisted binary and arguments)
  confirm   — shown to the user first; runs only after an explicit cryptographic token confirmation
  forbidden — never runs, regardless of confirmation

Default is `confirm`, not `auto`: a command has to positively match a safe,
structured, allowlisted schema to run without asking. Unknown = ask.
"""

import re
import shlex
from typing import Tuple, List, Optional

# Characters that execute subshells or substitutions
SUBSHELL_CHARS = re.compile(r"[`$]|<\(|>\(")

# Forbidden destructive, privilege escalation, or secret access patterns
FORBIDDEN_PATTERNS = [
    (r"\brm\s+(-[a-zA-Z]*r[a-zA-Z]*\s+)?(/|~|\$HOME|\*)\s*$", "recursive delete of a root path"),
    (r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f|\brm\s+-[a-zA-Z]*f[a-zA-Z]*r", "forced recursive delete"),
    (r"\b(mkfs|fdisk|parted|wipefs|dd)\b", "disk/partition destruction"),
    (r":\(\)\s*\{.*\};\s*:", "fork bomb"),
    (r"\b(sudo|doas|su|pkexec)\b", "privilege escalation"),
    (r"\bchmod\s+(-R\s+)?[0-7]*7[0-7]*7\b", "world-writable permissions"),
    (r"\bchown\s+-R\s+\S+\s+/\s*$", "recursive chown of /"),
    (r"(curl|wget)\b[^|]*\|\s*(ba)?sh\b", "piping a download into a shell"),
    (r"\b(shutdown|poweroff|halt|init\s+0)\b", "power off — use power menu"),
    (r">\s*/dev/(sd|nvme|mmc)", "writing to a block device"),
    (r"\b(pacman|yay|paru)\s+-R", "package removal"),
    (r"\b(history\s+-c|shred)\b", "evidence destruction"),
    (r"(\.ssh/|\.gnupg/|aios\.env|aios\.token|api[_-]?key|/etc/shadow|/etc/sudoers)", "touching secrets"),
    (r"\b(find|fd|xargs|grep|rg)\b[^|;&]*(-exec(dir)?\b|-delete\b|-fprintf?\b|--?(ok|okdir)\b)", "find/xargs running another command"),
    (r"\b(env|printenv)\b", "would print backend environment, including cloud API keys"),
    (r"\b(bash|sh|zsh|dash|csh|tcsh|ksh)\b", "direct shell interpreter invocation"),
    (r"\b(python|python3|perl|ruby|php|node)\s+-c\b", "inline script interpreter execution"),
]

# Read-only programs whose own flags write, delete or run something else
SIDE_EFFECT_FLAGS = [
    (r"^journalctl\b.*\s--(vacuum|rotate|flush|sync|relinquish|smart-relinquish|update-catalog|setup-keys)", "changes the system log"),
    (r"^(fd|find)\b.*\s(-x|-X|--exec(-batch)?|-fls)\b", "runs another program"),
    (r"^rg\b.*\s--(pre|hostname-bin)\b", "runs another program"),
    (r"^git\s+(branch|remote|stash|diff|log|show)\b.*\s(-[dDmMcCf]\b|--(delete|move|copy|force|output|ext-diff)\b|add\b|remove\b|rm\b|rename\b|set-url\b|prune\b)", "changes the repository"),
    (r"^(curl|wget)\b.*\s(-[a-zA-Z]*[oOTKdFX]\b|--(output|upload-file|config|data\S*|form|request)\b)", "writes a file or sends data"),
    (r"^ip\b.*\s(add|del|delete|change|replace|set|flush|append)\b", "changes the network"),
    (r"^nmcli\b.*\s(-s|--show-secrets)\b", "shows Wi-Fi passwords"),
    (r"^(date\s+(.*\s)?(-s|--set)\b|hostname\s+[^-\s])", "changes the system"),
]

# Allowlisted desktop apps for launch
GUI_APPS = {
    "firefox", "chromium", "google-chrome-stable", "brave",
    "kitty", "alacritty", "foot", "thunar", "nautilus", "dolphin",
    "code", "antigravity", "pavucontrol", "blueman-manager",
    "nm-connection-editor", "hyprlock",
}
AUTO_APPS = GUI_APPS | {
    "rofi", "grim", "swaync-client", "hyprpicker", "wl-copy", "wl-paste"
}
TERMINALS = {"kitty", "alacritty", "foot"}

# Positive allow-list regex patterns for safe single commands
AUTO_PATTERNS = [
    r"^(wpctl|pactl|pamixer)\s",
    r"^brightnessctl\s",
    r"^mkos-brightness\s+(up|down|get|set\s+\d+%?)$",
    r"^playerctl\s",
    r"^hyprctl\s+dispatch\s+'?hl\.dsp\.(focus|layout|window\.(move|float|fullscreen|pseudo|center|pin))\b",
    r"^hyprctl\s+(-j\s+)?(monitors|workspaces|clients|activewindow|devices|version|getoption|layers|binds)\b",
    r"^notify-send\s",
    r"^xdg-open\s+https?://",
    r"^(ls|cat|head|tail|grep|rg|find|fd|wc|du|df|free|uptime|date|cal|whoami|hostname|uname|lscpu|lsblk|lsusb|lspci|ip\s+(-br\s+|-4\s+|-6\s+)*(a|addr|link|route)|ss|nvidia-smi|sensors|top\s+-bn1|ps|pgrep|which|echo|printf|systemctl\s+(--user\s+)?(status|list-units|is-active|--failed)|journalctl|nmcli\s+(d|dev|device|c|con|connection|g|general|r|radio)\s+(show|status|list|wifi\s+list)|bluetoothctl\s+(devices|info|show|paired-devices)|lsmod|resolvectl\s+(status|statistics)|coredumpctl\s+(list|info)|upower\s+(-b|-d|-e|-i)|powerprofilesctl\s+(get|list)|pacman\s+-Q[iklmnoqsu]*)\b",
    r"^nmcli\s+(d|g|c|r)$",
    r"^(python3|pip)\s+--version$",
    r"^(git\s+(status|log|diff|branch|show|remote|stash\s+list))\b",
    r"^curl\s+(-[sSfL]+\s+|-m\s+\d+\s+)*https?://127\.0\.0\.1(:\d+)?(/\S*)?$",
]

_OPERATOR = re.compile(r"\|\||&&|\||;|&|\n|\r")

def split_ops(cmd: str) -> Tuple[List[str], List[str]]:
    """Split at the shell operators that are NOT inside quotes.

    → (segments, operators between them). `grep -E 'a|b'` is one segment; the
    & of 2>&1 is part of a redirection, not an operator."""
    segs, ops, cur, quote, i = [], [], "", "", 0
    while i < len(cmd):
        ch = cmd[i]
        if quote:
            if ch == "\\" and quote == '"' and i + 1 < len(cmd):
                cur += cmd[i:i + 2]; i += 2
                continue
            if ch == quote:
                quote = ""
        elif ch == "\\" and i + 1 < len(cmd):
            cur += cmd[i:i + 2]; i += 2
            continue
        elif ch in "'\"":
            quote = ch
        elif not (ch == "&" and cur.endswith(">")):
            m = _OPERATOR.match(cmd, i)
            if m:
                segs.append(cur.strip()); ops.append(m.group(0)); cur = ""; i = m.end()
                continue
        cur += ch; i += 1
    segs.append(cur.strip())
    return segs, ops

def parse_argv(cmd: str) -> Tuple[Optional[List[str]], Optional[str]]:
    """Safely tokenizes a command string into structured argv."""
    c = cmd.strip()
    if not c:
        return None, "empty command"
    try:
        tokens = shlex.split(c)
        if not tokens:
            return None, "empty command"
        return tokens, None
    except ValueError as e:
        return None, f"syntax error in command: {e}"

def is_forbidden(cmd: str, argv: Optional[List[str]] = None) -> Tuple[bool, str]:
    """Check if command matches any forbidden pattern or touches forbidden binaries/paths."""
    for pat, reason in FORBIDDEN_PATTERNS:
        if re.search(pat, cmd, re.IGNORECASE):
            return True, reason

    if argv:
        binary = argv[0].lower().split("/")[-1]
        if binary in ("sudo", "su", "doas", "pkexec"):
            return True, "privilege escalation"
        if binary in ("bash", "sh", "zsh", "dash", "ksh"):
            return True, "invoking shell interpreter directly"
        if binary in ("mkfs", "fdisk", "parted", "dd", "wipefs"):
            return True, "disk/partition destruction"
        if binary == "rm" and any(arg in ("/", "/*", "~", "$HOME") for arg in argv[1:]):
            return True, "recursive delete of critical path"

    return False, ""

def classify(cmd: str) -> Tuple[str, str]:
    """
    Classifies command into (tier, reason).
    Only strictly validated single-process allowlisted operations can be 'auto'.
    """
    c = cmd.strip()
    if not c:
        return "forbidden", "empty command"

    # Any subshell or command substitution requires confirmation
    if SUBSHELL_CHARS.search(c):
        return "confirm", "contains subshell or process substitution — needs your confirmation"

    # Check forbidden rules
    forbidden, why = is_forbidden(c)
    if forbidden:
        return "forbidden", why

    segments, ops = split_ops(c)
    # Several commands in a row (&&, ||, ;, &, newline) never auto-run
    if any(op != "|" for op in ops) or "\n" in c or "\r" in c:
        return "confirm", "contains command chaining or background execution — requires confirmation"

    # Pipes are allowed ONLY between safe read-only commands (e.g. ps aux | grep llama)
    pipe_segments = [seg for seg in segments if seg]

    def _is_safe_segment(s: str) -> bool:
        # Redirection (> or < or tee) strips read-only safety
        stripped = re.sub(r"2>\s*(&1|/dev/null)", "", s)
        if re.search(r"[><]|\btee\b", stripped):
            return False
        # Strip environment prefixes like LD_PRELOAD
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", s):
            return False
        if any(re.search(pat, s) for pat, _why in SIDE_EFFECT_FLAGS):
            return False
        first_word = s.split()[0].lower().split("/")[-1]
        if first_word in GUI_APPS:
            # opening an app is safe; its flags are not (kitty -e …, --renderer-cmd-prefix …)
            args = s.split()[1:]
            return not args or (first_word not in TERMINALS and not any(a.startswith("-") for a in args))
        if first_word == "rofi":
            return bool(re.fullmatch(r"rofi\s+-show\s+\w+", s))
        if first_word in AUTO_APPS:
            return True
        # a new, empty folder in the home folder: nothing hidden, no way up and out
        if re.fullmatch(r"mkdir( -p)? (~/[^\s'\"./~][^'\"~]*|(['\"])~/[^'\"./~][^'\"~]*\3)", s) and "/." not in s and "*" not in s:
            return True
        return any(re.match(p, s) for p in AUTO_PATTERNS)

    if all(_is_safe_segment(seg) for seg in pipe_segments):
        return "auto", "matches safe allow-list"

    return "confirm", "not on the safe auto allow-list — needs explicit confirmation"

def is_unsafe_plan(cmd: str) -> str:
    """Extra rules for commands the AI writes itself → why it is refused, or "".

    Deleting goes to the Trash, one named thing at a time: there is no shell to
    expand a wildcard, and "everything in Downloads" is not the AI's to decide."""
    for seg in split_ops(cmd)[0]:
        tokens = parse_argv(seg)[0] or [""]
        prog = tokens[0].split("/")[-1]
        if prog in ("rm", "unlink", "rmdir", "truncate"):
            return "I only move files to the Trash, never delete them for good"
        if prog in ("gio", "mv", "cp", "trash-put") and any(ch in t for t in tokens[1:] for ch in "*?["):
            return "I only do this to files you name, not to everything at once"
        if prog == "gio" and "trash" in tokens and any(
                t.rstrip("/") in ("", "~", ".", "..") or re.fullmatch(r"(~|/home/[^/]+)/[^/]+", t.rstrip("/")) and "." not in t.split("/")[-1]
                for t in tokens[2:] if not t.startswith("-")):
            return "that is a whole main folder"
    return ""

def argv(cmd: str) -> List[str]:
    """Safe tokenisation for logging/display."""
    tokens, err = parse_argv(cmd)
    return tokens if tokens else [cmd]
