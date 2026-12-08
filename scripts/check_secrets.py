"""Check a Streamlit secrets file before pasting it into Streamlit Cloud.

Prints only problems and key names, never the values, so it is safe to run and share.
Usage: python3 scripts/check_secrets.py [.streamlit/hosted-secrets.toml]
"""
import re
import sys
import tomllib

path = sys.argv[1] if len(sys.argv) > 1 else ".streamlit/hosted-secrets.toml"
with open(path, encoding="utf-8") as f:
    raw = f.read()

problems = []
# Checked on the whole text: splitlines() would treat U+2028/U+2029 as line breaks and hide them.
for n, line in enumerate(raw.split("\n"), 1):
    if re.search("[\u2028\u2029\u200b\ufeff]", line):
        problems.append(f"line {n}: an invisible character (often copied from a web page); retype the end of the line")
for n, line in enumerate(raw.split("\n"), 1):
    if re.search("[\u201c\u201d\u2018\u2019]", line):
        problems.append(f"line {n}: curly quotes; retype them as straight \" quotes")
    if "\t" in line or "\u00a0" in line:
        problems.append(f"line {n}: a tab or non-breaking space; retype the spaces")
    if "REPLACE" in line:
        problems.append(f"line {n}: still has a REPLACE placeholder")

try:
    data = tomllib.loads(raw)
except tomllib.TOMLDecodeError as e:
    problems.append(f"not valid TOML: {e}")
    data = None

if data is not None:
    need = {
        "DATABASE_URL": data.get("DATABASE_URL"),
        "OWNER_EMAILS": data.get("OWNER_EMAILS"),
        "[auth] redirect_uri": data.get("auth", {}).get("redirect_uri"),
        "[auth] cookie_secret": data.get("auth", {}).get("cookie_secret"),
        "[auth.google] client_id": data.get("auth", {}).get("google", {}).get("client_id"),
        "[auth.google] client_secret": data.get("auth", {}).get("google", {}).get("client_secret"),
        "[auth.google] server_metadata_url": data.get("auth", {}).get("google", {}).get("server_metadata_url"),
    }
    for key, value in need.items():
        if not isinstance(value, str) or not value:
            problems.append(f"{key}: missing")
        elif value != value.strip():
            problems.append(f"{key}: has a space at the start or end")
    url = need["DATABASE_URL"] or ""
    if url and not url.endswith("?sslmode=require"):
        problems.append("DATABASE_URL: should end in ?sslmode=require")
    if url and ":5432/" not in url:
        problems.append("DATABASE_URL: should use port 5432 (the session pooler)")
    if url and "[" in url:
        problems.append("DATABASE_URL: still has square brackets around the password")
    ru = need["[auth] redirect_uri"] or ""
    if ru and not (ru.startswith("https://") and ru.endswith(".streamlit.app/oauth2callback")):
        problems.append("[auth] redirect_uri: should be https://<app>.streamlit.app/oauth2callback")
    groq = data.get("GROQ_API_KEY")
    if groq is None and "GROQ_API_KEY" in str(data.get("auth", {})):
        problems.append("GROQ_API_KEY: it's under a [section]; move it above every [ ] heading")
    elif groq is not None and (not isinstance(groq, str) or not groq.startswith("gsk_") or groq != groq.strip()):
        problems.append("GROQ_API_KEY: optional, but if set it should start with gsk_ and have no spaces")
    cid = need["[auth.google] client_id"] or ""
    if cid and not cid.endswith(".apps.googleusercontent.com"):
        problems.append("[auth.google] client_id: should end in .apps.googleusercontent.com")

if problems:
    print("Fix these, then run the check again:")
    for p in problems:
        print(" -", p)
    sys.exit(1)
print("OK: valid TOML with all 7 values. Copy the whole file into Streamlit's Secrets box.")
