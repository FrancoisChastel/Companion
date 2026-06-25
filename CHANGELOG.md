# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0-alpha] — 2026-06-25

First public alpha. 🎉

### Added

- **Menu-bar app** (PyObjC / AppKit) with an `NSPopover` panel: paste text on
  top, sanitized text appears live below, one-click **Copy**.
- **PII Sanitizer** combining two detection layers via
  [Microsoft Presidio](https://microsoft.github.io/presidio/):
  - Algorithmic recognizers — emails, phones, credit cards (Luhn), SSNs, IBANs,
    IPs, crypto wallets, US/French street addresses, Outlook-style mail contacts,
    and API-key/secret/JWT/private-key blocks.
  - Model-based NER (spaCy) for people, organizations, and locations.
- **Five replacement styles**: consistent tokens, type labels, redact, mask,
  hash.
- **Multi-language detection**: English (`en_core_web_lg`) and French
  (`fr_core_news_md`), switchable from the panel and persisted.
- **Launch at login** toggle (installs a LaunchAgent).
- Lightweight installer **`.dmg`** for the alpha release.

### Fixed

- `⌘V` / `⌘C` / `⌘X` / `⌘A` / `⌘Z` now work inside the panel. Accessory apps have
  no Edit menu, so these key equivalents were never routed to the text view —
  now handled directly via `performKeyEquivalent_`.

### Known limitations

- Token consistency matches the exact detected string, not meaning (no
  coreference resolution yet).
- Detection is high quality but not perfect — always review output before
  pasting anything sensitive.
- The `.app` is unsigned for this alpha; macOS Gatekeeper requires a
  right-click → **Open** on first launch.

[0.1.0-alpha]: https://github.com/FrancoisChastel/Companion/releases/tag/v0.1.0-alpha
