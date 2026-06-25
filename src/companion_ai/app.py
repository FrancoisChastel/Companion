"""CompanionAI menu-bar app.

Clicking the 🛡️ icon drops a small panel down directly beneath it: paste text
into the top box and the sanitized version appears live in the box below. A
"Copy" button puts the clean text on your clipboard.

Built directly on AppKit (PyObjC, which ships with the rumps dependency) so the
panel can be a real NSPopover anchored to the status item.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

import objc
from AppKit import (
    NSApplication,
    NSApplicationActivationPolicyAccessory,
    NSBezelBorder,
    NSButton,
    NSButtonTypeSwitch,
    NSColor,
    NSEventModifierFlagCommand,
    NSEventModifierFlagDeviceIndependentFlagsMask,
    NSFont,
    NSImage,
    NSMakeRect,
    NSMinYEdge,
    NSPopover,
    NSPopoverBehaviorTransient,
    NSPopUpButton,
    NSScrollView,
    NSStatusBar,
    NSTextField,
    NSTextView,
    NSVariableStatusItemLength,
    NSView,
    NSViewController,
    NSViewWidthSizable,
)
from Foundation import NSObject, NSRunLoop, NSRunLoopCommonModes, NSTimer
from PyObjCTools import AppHelper

from . import launch_agent
from .clipboard import write_clipboard
from .config import load_config, save_config, with_value
from .tools.pii.anonymize import MODES, Mode, SanitizeResult
from .tools.pii.engine import SUPPORTED_LANGUAGES, PiiSanitizer

_LOG_PATH = Path.home() / ".config" / "companion_ai" / "debug.log"


def _log(message: str) -> None:
    """Append a timestamped line to the debug log (best effort)."""
    try:
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(_LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%H:%M:%S')} {message}\n")
    except Exception:
        pass


ICON_TITLE = "🛡️"
PANEL_W = 380
PANEL_H = 480
MARGIN = 14
DEBOUNCE_SECONDS = 0.3

# Short labels for the dropdown (the long descriptions don't fit), plus reverse map.
_MODE_SHORT = {
    Mode.TOKEN: "Tokens",
    Mode.LABEL: "Labels",
    Mode.REDACT: "Redact",
    Mode.MASK: "Mask",
    Mode.HASH: "Hash",
}
_LABEL_TO_MODE = {_MODE_SHORT[m]: m for m in MODES}

# Language picker labels.
_LANG_LABELS = {"en": "English", "fr": "Français"}
_LABEL_TO_LANG = {label: lang for lang, label in _LANG_LABELS.items()}

# Standard editing shortcuts. Accessory apps have no Edit menu, so these ⌘-keys
# would otherwise never reach the text view (only the right-click menu works).
_COMMAND_KEY_ACTIONS = {
    "v": "paste:",
    "c": "copy:",
    "x": "cut:",
    "a": "selectAll:",
    "z": "undo:",
}


def _summarize(result: SanitizeResult) -> str:
    if not result.counts:
        return "No PII detected"
    parts = [f"{n} {name}" for name, n in sorted(result.counts.items())]
    return "Removed: " + ", ".join(parts)


class PlainTextView(NSTextView):
    """A text view that always pastes as plain text.

    Content copied from Outlook, web pages, etc. arrives as rich text with image
    attachments. Routing every paste through ``pasteAsPlainText:`` keeps only the
    text and silently drops images and formatting.
    """

    def performKeyEquivalent_(self, event):
        # No Edit menu exists in an accessory app, so ⌘V/⌘C/⌘X/⌘A/⌘Z never get
        # dispatched through the usual menu key-equivalent path. Route them to the
        # matching responder action here so the keyboard works like any text field.
        flags = event.modifierFlags() & NSEventModifierFlagDeviceIndependentFlagsMask
        if flags == NSEventModifierFlagCommand:
            action = _COMMAND_KEY_ACTIONS.get(event.charactersIgnoringModifiers())
            if action is not None and NSApplication.sharedApplication().sendAction_to_from_(
                action, None, self
            ):
                return True
        return objc.super(PlainTextView, self).performKeyEquivalent_(event)

    def paste_(self, sender):
        self.pasteAsPlainText_(sender)
        self._notify_delegate()

    def pasteAsRichText_(self, sender):  # also catch the menu/alt path
        self.pasteAsPlainText_(sender)
        self._notify_delegate()

    def _notify_delegate(self):
        # pasteAsPlainText: doesn't reliably post NSTextDidChange, so prod the
        # delegate ourselves to keep the live output in sync after a paste.
        delegate = self.delegate()
        if delegate is not None and hasattr(delegate, "textDidChange_"):
            delegate.textDidChange_(None)


def _make_scroll_text(rect, *, editable: bool):
    """An NSScrollView wrapping a text view, returned as (scroll, textview)."""
    scroll = NSScrollView.alloc().initWithFrame_(rect)
    scroll.setHasVerticalScroller_(True)
    scroll.setBorderType_(NSBezelBorder)
    scroll.setAutohidesScrollers_(True)

    cls = PlainTextView if editable else NSTextView
    text = cls.alloc().initWithFrame_(NSMakeRect(0, 0, rect.size.width, rect.size.height))
    text.setMinSize_((0, 0))
    text.setMaxSize_((1.0e7, 1.0e7))
    text.setVerticallyResizable_(True)
    text.setHorizontallyResizable_(False)
    text.setAutoresizingMask_(NSViewWidthSizable)
    text.textContainer().setContainerSize_((rect.size.width, 1.0e7))
    text.textContainer().setWidthTracksTextView_(True)
    text.setFont_(NSFont.systemFontOfSize_(13))
    text.setRichText_(False)
    text.setImportsGraphics_(False)
    text.setAllowsImageEditing_(False)
    text.setEditable_(editable)
    text.setSelectable_(True)
    if not editable:
        text.setDrawsBackground_(True)
        text.setBackgroundColor_(NSColor.controlBackgroundColor())
    scroll.setDocumentView_(text)
    return scroll, text


def _label(rect, string, *, secondary: bool = False):
    field = NSTextField.labelWithString_(string)
    field.setFrame_(rect)
    if secondary:
        field.setFont_(NSFont.systemFontOfSize_(11))
        field.setTextColor_(NSColor.secondaryLabelColor())
    return field


class AppDelegate(NSObject):
    def init(self):
        self = objc.super(AppDelegate, self).init()
        if self is None:
            return None
        self.config = load_config()
        self.sanitizer = PiiSanitizer()
        self._timer = None
        self._ready = False
        return self

    # ---- lifecycle ---------------------------------------------------------

    def applicationDidFinishLaunching_(self, _notification):
        self._build_status_item()
        self._build_popover()
        threading.Thread(target=self._warm_up, daemon=True).start()

    def _build_status_item(self):
        self.status_item = NSStatusBar.systemStatusBar().statusItemWithLength_(
            NSVariableStatusItemLength
        )
        button = self.status_item.button()
        # Crisp template icon that adapts to light/dark menu bars; same shield
        # idea as the emoji. Falls back to the emoji on older macOS.
        image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            "lock.shield", "CompanionAI"
        )
        if image is not None:
            image.setTemplate_(True)
            button.setImage_(image)
        else:
            button.setTitle_(ICON_TITLE)
        button.setTarget_(self)
        button.setAction_("togglePopover:")

    def _build_popover(self):
        view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, PANEL_W, PANEL_H))
        inner_w = PANEL_W - 2 * MARGIN

        # Laid out top-to-bottom (AppKit origin is bottom-left, so high y = top).
        y = PANEL_H - MARGIN - 22
        view.addSubview_(_label(NSMakeRect(MARGIN, y + 3, inner_w - 120, 18), "Paste text to sanitize"))

        # Language picker (top-right).
        self.lang_popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
            NSMakeRect(PANEL_W - MARGIN - 110, y - 2, 110, 26), False
        )
        self.lang_popup.addItemsWithTitles_([_LANG_LABELS[lang] for lang in SUPPORTED_LANGUAGES])
        self.lang_popup.selectItemWithTitle_(_LANG_LABELS.get(self.config["language"], "English"))
        self.lang_popup.setToolTip_("Detection language")
        self.lang_popup.setTarget_(self)
        self.lang_popup.setAction_("languageChanged:")
        view.addSubview_(self.lang_popup)

        y -= 152
        in_scroll, self.input_text = _make_scroll_text(
            NSMakeRect(MARGIN, y, inner_w, 150), editable=True
        )
        self.input_text.setDelegate_(self)
        view.addSubview_(in_scroll)

        # Mode dropdown + Sanitize + Copy row.
        y -= 34
        self.mode_popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
            NSMakeRect(MARGIN, y, 130, 26), False
        )
        self.mode_popup.addItemsWithTitles_([_MODE_SHORT[m] for m in MODES])
        self.mode_popup.selectItemWithTitle_(_MODE_SHORT[Mode(self.config["mode"])])
        self.mode_popup.setToolTip_("Replacement style")
        self.mode_popup.setTarget_(self)
        self.mode_popup.setAction_("modeChanged:")
        view.addSubview_(self.mode_popup)

        sanitize_button = NSButton.alloc().initWithFrame_(NSMakeRect(MARGIN + 138, y, 96, 26))
        sanitize_button.setTitle_("Sanitize")
        sanitize_button.setBezelStyle_(1)
        sanitize_button.setKeyEquivalent_("\r")  # default button (Return)
        sanitize_button.setTarget_(self)
        sanitize_button.setAction_("sanitizeClicked:")
        view.addSubview_(sanitize_button)

        self.copy_button = NSButton.alloc().initWithFrame_(
            NSMakeRect(PANEL_W - MARGIN - 92, y, 92, 26)
        )
        self.copy_button.setTitle_("Copy")
        self.copy_button.setBezelStyle_(1)  # rounded
        self.copy_button.setTarget_(self)
        self.copy_button.setAction_("copyResult:")
        view.addSubview_(self.copy_button)

        y -= 24
        view.addSubview_(_label(NSMakeRect(MARGIN, y, inner_w, 16), "Sanitized output", secondary=True))

        y -= 152
        out_scroll, self.output_text = _make_scroll_text(
            NSMakeRect(MARGIN, y, inner_w, 150), editable=False
        )
        view.addSubview_(out_scroll)

        # "Launch at login" toggle sits just above the footer.
        self.login_checkbox = NSButton.alloc().initWithFrame_(NSMakeRect(MARGIN, MARGIN + 24, 220, 18))
        self.login_checkbox.setButtonType_(NSButtonTypeSwitch)
        self.login_checkbox.setTitle_("Launch at login")
        self.login_checkbox.setState_(1 if launch_agent.is_enabled() else 0)
        self.login_checkbox.setTarget_(self)
        self.login_checkbox.setAction_("toggleLogin:")
        view.addSubview_(self.login_checkbox)

        # Footer: status / counts on the left, Quit on the right.
        self.status_label = _label(NSMakeRect(MARGIN, MARGIN - 2, inner_w - 70, 16), "Loading model…", secondary=True)
        view.addSubview_(self.status_label)

        quit_button = NSButton.alloc().initWithFrame_(NSMakeRect(PANEL_W - MARGIN - 60, MARGIN - 6, 60, 24))
        quit_button.setTitle_("Quit")
        quit_button.setBezelStyle_(1)
        quit_button.setTarget_(self)
        quit_button.setAction_("quit:")
        view.addSubview_(quit_button)

        controller = NSViewController.alloc().init()
        controller.setView_(view)

        self.popover = NSPopover.alloc().init()
        self.popover.setContentSize_((PANEL_W, PANEL_H))
        self.popover.setBehavior_(NSPopoverBehaviorTransient)
        self.popover.setContentViewController_(controller)

    def _warm_up(self):
        _log("warm_up: start")
        try:
            self.sanitizer.warm_up()
            self._ready = True
            _log("warm_up: ready")
            AppHelper.callAfter(self._set_status, "Ready — paste above")
        except Exception as exc:  # surface, don't swallow
            _log(f"warm_up: ERROR {exc!r}")
            AppHelper.callAfter(self._set_status, f"Model error: {exc}")

    # ---- actions -----------------------------------------------------------

    def togglePopover_(self, sender):
        if self.popover.isShown():
            self.popover.performClose_(sender)
            return
        button = self.status_item.button()
        self.popover.showRelativeToRect_ofView_preferredEdge_(
            button.bounds(), button, NSMinYEdge
        )
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        # Make the popover window key so keyboard input (incl. ⌘V) is delivered.
        window = self.popover.contentViewController().view().window()
        if window is not None:
            window.makeKeyAndOrderFront_(None)
            window.makeFirstResponder_(self.input_text)
        _log(f"popover shown; key={window.isKeyWindow() if window else 'no-window'} ready={self._ready}")

    def textDidChange_(self, _notification):
        _log("textDidChange")
        self._schedule_sanitize()

    def sanitizeClicked_(self, _sender):
        _log("sanitizeClicked")
        self._sanitize_now()

    def modeChanged_(self, _sender):
        mode = _LABEL_TO_MODE.get(self.mode_popup.titleOfSelectedItem(), Mode.TOKEN)
        self.config = save_config(with_value(self.config, "mode", mode.value))
        self._sanitize_now()

    def languageChanged_(self, _sender):
        lang = _LABEL_TO_LANG.get(self.lang_popup.titleOfSelectedItem(), "en")
        self.config = save_config(with_value(self.config, "language", lang))
        self._sanitize_now()

    def copyResult_(self, _sender):
        text = self.output_text.string()
        if text and write_clipboard(text):
            self._set_status("Copied to clipboard ✓")

    def toggleLogin_(self, sender):
        try:
            if sender.state():
                launch_agent.enable()
                self._set_status("Launch at login: on")
            else:
                launch_agent.disable()
                self._set_status("Launch at login: off")
        except Exception as exc:
            _log(f"toggleLogin: ERROR {exc!r}")
            self._set_status(f"Login toggle failed: {exc}")
            sender.setState_(1 if launch_agent.is_enabled() else 0)

    def quit_(self, _sender):
        NSApplication.sharedApplication().terminate_(self)

    # ---- sanitize ----------------------------------------------------------

    def _schedule_sanitize(self):
        if self._timer is not None:
            self._timer.invalidate()
        # Add the timer in common modes so it still fires while the user is
        # interacting with the popover's text view (default-mode timers don't).
        timer = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(
            DEBOUNCE_SECONDS, self, "fireSanitize:", None, False
        )
        NSRunLoop.currentRunLoop().addTimer_forMode_(timer, NSRunLoopCommonModes)
        self._timer = timer

    def fireSanitize_(self, _timer):
        _log("fireSanitize")
        self._timer = None
        self._sanitize_now()

    def _sanitize_now(self):
        # Convert the NSString to a real Python str defensively.
        raw = self.input_text.string()
        text = str(raw) if raw is not None else ""
        _log(f"sanitize_now: len={len(text)} ready={self._ready}")
        if not text.strip():
            self.output_text.setString_("")
            self._set_status("Ready — paste above" if self._ready else "Loading model…")
            return
        if not self._ready:
            self._set_status("Loading model… try again in a moment")
            return
        try:
            result = self.sanitizer.sanitize(
                text,
                language=self.config["language"],
                mode=Mode(self.config["mode"]),
                entities=self.config["entities"],
                score_threshold=self.config["score_threshold"],
            )
        except Exception as exc:
            import traceback
            _log("sanitize_now: ERROR " + repr(exc) + "\n" + traceback.format_exc())
            self._set_status(f"Error: {type(exc).__name__} — see debug.log")
            return
        self.output_text.setString_(result.text)
        self._set_status(_summarize(result))
        _log(f"sanitize_now: done counts={dict(result.counts)}")

    def _set_status(self, message: str):
        self.status_label.setStringValue_(message)


def main() -> None:
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    delegate = AppDelegate.alloc().init()
    app.setDelegate_(delegate)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
