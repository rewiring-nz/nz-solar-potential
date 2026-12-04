"""Shared-password gate added to every published HTML page.

The site is meant for invited viewers only until launch. GitHub Pages serves
static files, so the gate runs in the browser: a page without the password
stops loading before its own scripts run and shows a password box instead.
A correct password is remembered in that browser (localStorage) until it
changes. There are no user accounts.

This keeps out casual visitors, search engines and anyone handed a bare link.
It is not access control: the repository and the tile bucket are public, so a
determined reader can get at the data without the password.

Set or change the password:   python tools/site_gate.py --set-password
Remove the gate:              set PASSWORD_SHA256 below to ""
The gate is added only in the built site (tools/build_static_site.py), so
local previews are not gated.
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import re
from pathlib import Path

# SHA-256 of the shared password, as lowercase hex. Empty disables the gate.
PASSWORD_SHA256 = "23a0a741d564583902b12b27ba23d25753fd3e7c519a19561ed569f815628503"

NOINDEX = '<meta name="robots" content="noindex, nofollow">'
ROBOTS_TXT = "User-agent: *\nDisallow: /\n"

_SCRIPT = """<script>(function(){
var H="%s",K="site_gate";
try{if(localStorage.getItem(K)===H)return;}catch(e){}
window.stop();
document.documentElement.innerHTML='<head><meta name="viewport" content="width=device-width,initial-scale=1"><title>NZ Rooftop Solar Potential</title><style>body{font:16px system-ui,sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;background:#f4f5f2;color:#1d2b22}form{background:#fff;padding:28px 32px;border-radius:10px;box-shadow:0 2px 12px rgba(0,0,0,.08);display:flex;flex-direction:column;gap:12px;min-width:260px}h1{font-size:18px;margin:0}p{margin:0;font-size:14px;color:#55625a}input,button{font:inherit;padding:9px 11px;border-radius:6px;border:1px solid #c9cfc8}button{background:#1f6b45;color:#fff;border:0;cursor:pointer}#e{color:#b3261e;font-size:14px;min-height:1em}</style></head><body><form id="f"><h1>NZ Rooftop Solar Potential</h1><p>This preview is not public yet.</p><input id="p" type="password" placeholder="Password" autocomplete="current-password" autofocus><button>Open the map</button><div id="e"></div></form></body>';
document.getElementById("f").addEventListener("submit",function(ev){
ev.preventDefault();
var v=new TextEncoder().encode(document.getElementById("p").value);
crypto.subtle.digest("SHA-256",v).then(function(b){
var h=Array.prototype.map.call(new Uint8Array(b),function(x){return("0"+x.toString(16)).slice(-2);}).join("");
if(h===H){try{localStorage.setItem(K,h);}catch(e){}location.reload();}
else{document.getElementById("e").textContent="That password is not right.";}
});
});
})();</script>"""

_HEAD = re.compile(r"<head(\s[^>]*)?>", re.IGNORECASE)


def gate_html(html: str, password_sha256: str = PASSWORD_SHA256) -> str:
    """The page with the noindex tag and, when a password is set, the gate
    script as the first thing in <head>, so it runs before anything else."""
    tags = NOINDEX + (_SCRIPT % password_sha256 if password_sha256 else "")
    match = _HEAD.search(html)
    if match:
        return html[:match.end()] + tags + html[match.end():]
    return tags + html


def gate_site(output: Path, password_sha256: str = PASSWORD_SHA256) -> None:
    """Gate every HTML page in the built site and tell crawlers to stay out."""
    for page in Path(output).rglob("*.html"):
        page.write_text(gate_html(page.read_text(encoding="utf-8"), password_sha256),
                        encoding="utf-8")
    (Path(output) / "robots.txt").write_text(ROBOTS_TXT, encoding="utf-8")


def _set_password() -> int:
    password = getpass.getpass("New site password: ")
    if not password or password != getpass.getpass("Again: "):
        print("Passwords empty or different; nothing changed.")
        return 1
    digest = hashlib.sha256(password.encode("utf-8")).hexdigest()
    path = Path(__file__)
    text = re.sub(r'^PASSWORD_SHA256 = ".*"$', f'PASSWORD_SHA256 = "{digest}"',
                  path.read_text(encoding="utf-8"), count=1, flags=re.MULTILINE)
    path.write_text(text, encoding="utf-8")
    print(f"Set. Commit {path.name} and merge to main to publish it.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--set-password", action="store_true")
    if parser.parse_args().set_password:
        raise SystemExit(_set_password())
    parser.print_help()
