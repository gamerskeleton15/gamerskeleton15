#!/usr/bin/env python3
"""Builds profile-card.svg from card.template.svg using live GitHub data.

Usage:
  python scripts/generate_card.py            # real data (needs GITHUB_TOKEN)
  python scripts/generate_card.py --sample   # fake data, for testing offline
"""
import json
import os
import sys
import urllib.request
from collections import Counter
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.github.com/graphql"


THEMES = {
    # matches the purple README theme
    "purple": {
        "BG1": "#160a22", "BG2": "#07050c", "GRID": "#2a1a3d", "DOT_BG": "#0d0914",
        "DOT_FG": "#e8d7ff", "MATRIX": "#c59bff", "MUTED": "#b89ad8", "ACCENT": "#c59bff",
        "NAME_STROKE": "#a66ccd", "TEXT": "#e8d7ff", "SUB": "#b89ad8", "STAT_VALUE": "#f5ebff",
        "BORDER": "#4a2466", "DIVIDER": "#33194d", "RING1": "#c59bff", "RING2": "#a66ccd",
    },
    # original navy and yellow look
    "navy": {
        "BG1": "#0a1022", "BG2": "#04060f", "GRID": "#1b2745", "DOT_BG": "#0d1429",
        "DOT_FG": "#b9c4dc", "MATRIX": "#d9c27a", "MUTED": "#6f7d9c", "ACCENT": "#e8d44d",
        "NAME_STROKE": "#8f9bb8", "TEXT": "#e9edf7", "SUB": "#7d8aa8", "STAT_VALUE": "#f2f5fc",
        "BORDER": "#2a3550", "DIVIDER": "#222d49", "RING1": "#b79d4a", "RING2": "#5f78b8",
    },
}

NO_MOTION_CSS = ".ring,.ring2,.scan,.blink,.pulse{animation:none}"

QUERY_USER = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection { contributionCalendar { totalContributions } }
  }
}"""

QUERY_REPOS = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, first: 100, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes { isFork stargazerCount primaryLanguage { name } }
    }
  }
}"""


def gql(query, variables, token):
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]


def fetch_live(cfg):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is not set")
    login = cfg["username"]

    user = gql(QUERY_USER, {"login": login}, token)["user"]
    followers = user["followers"]["totalCount"]
    contributions = user["contributionsCollection"]["contributionCalendar"]["totalContributions"]

    repos, cursor = [], None
    while True:
        page = gql(QUERY_REPOS, {"login": login, "cursor": cursor}, token)["user"]["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    if not cfg.get("include_forks", False):
        repos = [r for r in repos if not r["isFork"]]

    langs = Counter(r["primaryLanguage"]["name"] for r in repos if r["primaryLanguage"])
    return {
        "repos": len(repos),
        "stars": sum(r["stargazerCount"] for r in repos),
        "contributions": contributions,
        "followers": followers,
        "top_langs": [name for name, _ in langs.most_common(3)],
    }


def sample():
    return {"repos": 11, "stars": 11, "contributions": 181, "followers": 3,
            "top_langs": ["JavaScript", "TypeScript", "HTML"]}


def main():
    cfg = json.loads((ROOT / "card.config.json").read_text())
    data = sample() if "--sample" in sys.argv else fetch_live(cfg)

    words = cfg["name"].split()
    line1 = " ".join(words[:-1]) if len(words) > 1 else cfg["name"]
    line2 = words[-1] if len(words) > 1 else ""

    stack = cfg.get("stack", "auto")
    if stack == "auto":
        stack = " / ".join(data["top_langs"]) or "Developer"

    values = {
        "NAME": cfg["name"],
        "NAME_LINE1": line1,
        "NAME_LINE2": line2,
        "USERNAME": cfg["username"],
        "USERNAME_UPPER": cfg["username"].upper(),
        "TAGLINE": cfg.get("tagline", ""),
        "STACK": stack,
        "REPOS": f'{data["repos"]:,}',
        "STARS": f'{data["stars"]:,}',
        "CONTRIBUTIONS": f'{data["contributions"]:,}',
        "FOLLOWERS": f'{data["followers"]:,}',
    }

    colors = dict(THEMES.get(cfg.get("theme", "purple"), THEMES["purple"]))
    for key, val in cfg.get("colors", {}).items():  # per-color overrides
        colors[key.upper()] = val
    for key, val in colors.items():
        values["C_" + key] = val
    values["EXTRA_CSS"] = "" if cfg.get("animations", True) else NO_MOTION_CSS

    svg = (ROOT / "card.template.svg").read_text()
    for key, val in values.items():
        svg = svg.replace("{{" + key + "}}", escape(str(val)))

    (ROOT / "profile-card.svg").write_text(svg)
    print("Updated profile-card.svg:", {k: values[k] for k in ("REPOS", "STARS", "CONTRIBUTIONS", "FOLLOWERS", "STACK")})


if __name__ == "__main__":
    main()
