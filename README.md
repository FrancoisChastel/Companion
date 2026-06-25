# CompanionAI 🛡️

[![CI](https://github.com/FrancoisChastel/Companion/actions/workflows/ci.yml/badge.svg)](https://github.com/FrancoisChastel/Companion/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/FrancoisChastel/Companion?include_prereleases&sort=semver)](https://github.com/FrancoisChastel/Companion/releases)
[![Platform: macOS](https://img.shields.io/badge/platform-macOS%2012%2B-lightgrey.svg)](#setup)

A local **macOS menu-bar toolbox** for working with LLMs. Everything runs
on-device — **no text ever leaves your machine**.

> ⚠️ **Alpha.** This is an early release. Detection is good but not perfect, and
> the `.app` is not yet code-signed. Always review the output before pasting
> anything sensitive into an LLM.

The first tool is a **PII Sanitizer**. Click the menu-bar icon and a small panel
drops down right beneath it: paste text on top, and the scrubbed version appears
live in the box below, ready to copy into ChatGPT, Claude, or anything else.

```
┌─ 🛡️ ─────────────────────────────┐
│ Paste text to sanitize            │
│ ┌───────────────────────────────┐ │
│ │ Hi, I'm Marie Dubois          │ │
│ │ (marie.dubois@acme.fr).       │ │
│ └───────────────────────────────┘ │
│ [Consistent tokens ▾]  [Copy]     │
│ Sanitized output                  │
│ ┌───────────────────────────────┐ │
│ │ Hi, I'm <PERSON_1>            │ │
│ │ (<EMAIL_ADDRESS_1>).          │ │
│ └───────────────────────────────┘ │
│ Removed: 1 EMAIL_ADDRESS, 1 PERSON │
└────────────────────────────────────┘
```

## How detection works — models *and* algorithms

Detection combines two layers, via [Microsoft Presidio](https://microsoft.github.io/presidio/):

- **Algorithms** — deterministic regex/checksum recognizers: emails, phone
  numbers, credit cards (Luhn), SSNs, IBANs, IP addresses, crypto wallets, plus
  custom recognizers for **street addresses** (US & French layouts), **mail-client
  contacts** (the Outlook `Name <email>` / `"Last, First" <email>` shape, collapsed
  to one token), and for **secrets you never want to leak**: OpenAI/Anthropic/AWS/
  GitHub/Google/Slack/Stripe keys, JWTs, and private-key blocks.
- **Model** — a spaCy NER model (`en_core_web_lg`) for entities that have no
  fixed shape: people (incl. first names), organizations/companies, locations.

## Replacement styles

Choose from the **Replacement style** submenu:

| Style | Example output | Notes |
|-------|----------------|-------|
| **Consistent tokens** (default) | `<PERSON_1>` … `<PERSON_1>` | Same value → same token, so the LLM still sees who relates to whom. Best for LLMs. |
| Type labels | `<PERSON>` | Type only, no numbering. |
| Redact | `[REDACTED]` | Removes the value. |
| Mask | `••••••` | Bullet run. |
| Hash | `<PERSON:ab12cd34>` | Stable, irreversible. |

## Languages

English and French are supported. Pick the detection language from the dropdown
in the top-right of the panel (it persists). Each language uses its own spaCy
model: `en_core_web_lg` and `fr_core_news_md`.

## Install

### Option A — Download the alpha DMG (easiest)

1. Grab `Companion-0.1.0-alpha.dmg` from the
   [latest release](https://github.com/FrancoisChastel/Companion/releases).
2. Open the DMG and drag **Companion.app** into **Applications**.
3. Because this alpha isn't code-signed yet, the **first** launch must be:
   **right-click Companion.app → Open → Open** (a plain double-click is blocked
   by Gatekeeper).
4. The first launch opens a Terminal window and downloads ~490MB of language
   models — a one-time, fully on-device setup. After that, look for the shield
   icon in your menu bar.

> Requires macOS 12+ and `python3` (install with `xcode-select --install` if
> needed).

### Option B — Run from source

Requires macOS and Python 3.11+ (tested on 3.14).

```bash
git clone git@github.com:FrancoisChastel/Companion.git
cd Companion
./setup.sh        # creates .venv, installs deps, downloads the spaCy models
./run.sh          # launches the menu-bar app — look for 🛡️ in the menu bar
```

Override the models if you want (e.g. a lighter English model):

```bash
EN_SPACY_MODEL=en_core_web_sm FR_SPACY_MODEL=fr_core_news_sm ./setup.sh
```

## Usage

1. Click **🛡️** in the menu bar — a panel drops down beneath it.
2. Paste your text into the **top** box.
3. The **bottom** box updates live with the sanitized text; the footer says what
   was removed.
4. Hit **Copy result** and paste it into your LLM.

Pick a **replacement style** from the dropdown; the choice persists to
`~/.config/companion_ai/config.json` (along with which entities are detected).

### Launch at login

Tick **Launch at login** in the panel to start CompanionAI automatically. It
installs a LaunchAgent at `~/Library/LaunchAgents/co.chastel.companionai.plist`;
untick to remove it.

The menu-bar icon is the `lock.shield` SF Symbol (a template image that adapts
to light/dark menu bars), with the 🛡️ emoji as a fallback on older macOS.

## Project layout

```
src/companion_ai/
├── app.py                 # menu-bar app + popover panel (PyObjC, entry point)
├── config.py              # persisted settings
├── clipboard.py           # pbcopy/pbpaste wrapper
└── tools/pii/
    ├── engine.py          # Presidio + spaCy + custom recognizers → spans
    ├── recognizers.py     # custom secret/key + address regexes (algorithm layer)
    └── anonymize.py       # overlap resolution + replacement styles (pure)
tests/                     # unit tests (pure) + integration tests (real model)
```

## Tests

```bash
.venv/bin/python -m pytest -q
```

The pure unit tests run anywhere; the integration tests auto-skip if the spaCy
model isn’t installed.

## Known limitations

- Token consistency matches on the **exact detected string**, not meaning:
  "Marie Dubois" and a later bare "Marie" may get different tokens. Coreference
  resolution is out of scope for v1.
- Detection is high-quality but not perfect — always glance at the result
  (use preview mode) before pasting anything sensitive.

## Building the installer DMG

The alpha ships as a lightweight installer DMG: a small `.app` wrapper bundles
the source and, on first launch, builds a venv and downloads the models into
`~/Library/Application Support/CompanionAI`.

```bash
./packaging/build_dmg.sh 0.1.0-alpha
# -> packaging/dist/Companion-0.1.0-alpha.dmg
```

## Roadmap

- Global hotkey for one-keystroke sanitizing.
- Ship a **code-signed & notarized** `.app` so the first launch needs no
  right-click workaround.
- Self-contained bundle (py2app) so no Python or network is needed on first run.
- More toolbox tools (the `tools/` package is built to grow).

## Contributing

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). The one hard
rule: nothing that sends text off the machine. Bug reports and feature ideas go
through the issue templates.

## License

[MIT](LICENSE) © 2026 François Chastel.
