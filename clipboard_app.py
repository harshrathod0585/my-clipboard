#!/usr/bin/env python3
"""Clipboard Manager — frequency-sorted, menu bar popover."""

import os, json, objc

try:
    from AppKit import NSPasteboardTypeString
except ImportError:
    NSPasteboardTypeString = "public.utf8-plain-text"

from AppKit import (
    NSApplication, NSApp, NSPopover, NSViewController,
    NSMenu, NSMenuItem, NSStatusBar, NSColor, NSFont, NSView,
    NSTextField, NSButton, NSBezierPath,
    NSApplicationActivationPolicyAccessory,
    NSMakeSize, NSMakeRect, NSMakePoint,
    NSRectEdgeMaxY,
    NSPasteboard,
)
from Foundation import NSObject, NSTimer

CLIP_FILE = os.path.expanduser("~/.clipboard_manager.json")
PAGE_SIZE = 10
ITEM_H    = 40
HEADER_H  = 36
FOOTER_H  = 32
W         = 400
H         = HEADER_H + PAGE_SIZE * ITEM_H + FOOTER_H  # 468

# Semi-transparent blacks — let NSPopover glass blur show through
C_BG      = NSColor.colorWithWhite_alpha_(0.07, 0.88)
C_CHROME  = NSColor.colorWithWhite_alpha_(0.04, 0.93)
C_HOVER   = NSColor.colorWithWhite_alpha_(1.0, 0.09)
C_SEL     = NSColor.colorWithRed_green_blue_alpha_(0.22, 0.44, 0.85, 0.38)
C_TEXT    = NSColor.colorWithWhite_alpha_(0.92, 1.0)
C_MUTED   = NSColor.colorWithWhite_alpha_(0.40, 1.0)
C_DIV     = NSColor.colorWithWhite_alpha_(1.0, 0.10)

POPOVER_TRANSIENT = 1


# ── Ghost search field — zero focus ring ever ─────────────────────────────────

class GhostField(NSTextField):
    @objc.python_method
    def _noop(self): pass

    def focusRingType(self):
        return 0  # NSFocusRingTypeNone

    def drawFocusRingMask(self):
        pass

    def focusRingMaskBounds(self):
        from Foundation import NSZeroRect
        return NSZeroRect


# ── Storage ───────────────────────────────────────────────────────────────────

def load_history():
    try:
        with open(CLIP_FILE) as f:
            return json.load(f)
    except Exception:
        return []


def save_history(items):
    with open(CLIP_FILE, "w") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


# ── Custom views (drawRect_ avoids CGColor bridging issues) ───────────────────

class FilledView(NSView):
    _fill = None

    def setFill_(self, c):
        self._fill = c

    def drawRect_(self, rect):
        if self._fill:
            self._fill.setFill()
            NSBezierPath.fillRect_(rect)



class RowView(NSView):
    _label    = None
    _item     = None
    _hover    = False
    _on_click = None  # Python callable set by AppDelegate

    def acceptsFirstMouse_(self, event):
        return True

    def mouseDown_(self, event):
        if self._on_click:
            self._on_click()

    def drawRect_(self, rect):
        if self._hover:
            C_HOVER.setFill()
            NSBezierPath.fillRect_(rect)
        C_DIV.setFill()
        NSBezierPath.fillRect_(NSMakeRect(0, 0, rect.size.width, 1))

    def mouseEntered_(self, event):
        self._hover = True
        self.setNeedsDisplay_(True)

    def mouseExited_(self, event):
        self._hover = False
        self.setNeedsDisplay_(True)

    def updateTrackingAreas(self):
        for area in self.trackingAreas():
            self.removeTrackingArea_(area)
        from AppKit import NSTrackingArea
        area = NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            self.bounds(), 0x23, self, None
        )
        self.addTrackingArea_(area)


class GlassBtnView(NSView):
    _lbl   = None
    _btn   = None
    _hover = False

    def drawRect_(self, rect):
        a = 0.14 if self._hover else 0.08
        path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect, 5.0, 5.0)
        NSColor.colorWithWhite_alpha_(1.0, a).setFill()
        path.fill()
        NSColor.colorWithWhite_alpha_(1.0, 0.18).setStroke()
        path.setLineWidth_(0.5)
        path.stroke()

    def mouseEntered_(self, event):
        self._hover = True
        self.setNeedsDisplay_(True)

    def mouseExited_(self, event):
        self._hover = False
        self.setNeedsDisplay_(True)

    def updateTrackingAreas(self):
        for a in self.trackingAreas():
            self.removeTrackingArea_(a)
        from AppKit import NSTrackingArea
        self.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            self.bounds(), 0x23, self, None
        ))


# ── Module-level UI helpers (avoid ObjC class dispatch) ──────────────────────

def make_row(frame, index):
    row = RowView.alloc().initWithFrame_(frame)
    w, h = frame.size.width, frame.size.height

    lbl = NSTextField.alloc().initWithFrame_(NSMakeRect(14, (h - 15) // 2, w - 20, 15))
    lbl.setBezeled_(False)
    lbl.setDrawsBackground_(False)
    lbl.setEditable_(False)
    lbl.setSelectable_(False)
    lbl.setTextColor_(C_TEXT)
    lbl.setFont_(NSFont.systemFontOfSize_(13))
    lbl.setLineBreakMode_(4)
    row.addSubview_(lbl)
    row._label = lbl
    return row


def make_glass_btn(title, frame, parent):
    v = GlassBtnView.alloc().initWithFrame_(frame)
    w, h = frame.size.width, frame.size.height
    lbl = NSTextField.alloc().initWithFrame_(NSMakeRect(0, (h - 13) // 2, w, 13))
    lbl.setStringValue_(title)
    lbl.setBezeled_(False)
    lbl.setDrawsBackground_(False)
    lbl.setEditable_(False)
    lbl.setSelectable_(False)
    lbl.setTextColor_(C_TEXT)
    lbl.setFont_(NSFont.systemFontOfSize_(11))
    lbl.setAlignment_(1)
    v._lbl = lbl
    v.addSubview_(lbl)
    btn = NSButton.alloc().initWithFrame_(NSMakeRect(0, 0, w, h))
    btn.setBordered_(False)
    btn.setTitle_("")
    v._btn = btn
    v.addSubview_(btn)
    parent.addSubview_(v)
    return v


def make_info_lbl(text, frame, parent, align=0):
    l = NSTextField.alloc().initWithFrame_(frame)
    l.setStringValue_(text)
    l.setBezeled_(False)
    l.setDrawsBackground_(False)
    l.setEditable_(False)
    l.setSelectable_(False)
    l.setTextColor_(C_MUTED)
    l.setFont_(NSFont.systemFontOfSize_(11))
    l.setAlignment_(align)
    parent.addSubview_(l)
    return l


# ── View Controller ───────────────────────────────────────────────────────────

class ClipViewController(NSViewController):
    _rows = None

    def loadView(self):
        root = FilledView.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))
        root.setFill_(C_BG)

        # ── Header ──────────────────────────────────────────────────
        hdr = FilledView.alloc().initWithFrame_(NSMakeRect(0, H - HEADER_H, W, HEADER_H))
        hdr.setFill_(C_CHROME)
        root.addSubview_(hdr)

        hdiv = FilledView.alloc().initWithFrame_(NSMakeRect(0, 0, W, 1))
        hdiv.setFill_(C_DIV)
        hdr.addSubview_(hdiv)

        self.searchField = GhostField.alloc().initWithFrame_(
            NSMakeRect(14, (HEADER_H - 15) // 2, W - 28, 15)
        )
        self.searchField.setPlaceholderString_("Search")
        self.searchField.setBezeled_(False)
        self.searchField.setBordered_(False)
        self.searchField.setDrawsBackground_(False)
        self.searchField.setEditable_(True)
        self.searchField.setSelectable_(True)
        self.searchField.setTextColor_(C_TEXT)
        self.searchField.setFont_(NSFont.systemFontOfSize_(12))
        self.searchField.setFocusRingType_(0)
        self.searchField.cell().setFocusRingType_(0)
        hdr.addSubview_(self.searchField)

        # ── Item rows ────────────────────────────────────────────────
        self._rows = []
        list_top = H - HEADER_H
        for i in range(PAGE_SIZE):
            y = list_top - (i + 1) * ITEM_H
            row = make_row(NSMakeRect(0, y, W, ITEM_H), i)
            root.addSubview_(row)
            self._rows.append(row)

        # ── Footer ──────────────────────────────────────────────────
        foot = FilledView.alloc().initWithFrame_(NSMakeRect(0, 0, W, FOOTER_H))
        foot.setFill_(C_CHROME)
        root.addSubview_(foot)

        # footer top divider
        fdiv = FilledView.alloc().initWithFrame_(NSMakeRect(0, FOOTER_H - 1, W, 1))
        fdiv.setFill_(C_DIV)
        foot.addSubview_(fdiv)

        self.prevBtn   = make_glass_btn("← Prev", NSMakeRect(6,      5, 68, 22), foot)
        self.pageLabel = make_info_lbl("",        NSMakeRect(78, 9, W - 156, 14), foot, align=1)
        self.nextBtn   = make_glass_btn("Next →", NSMakeRect(W - 74, 5, 68, 22), foot)

        self.setView_(root)

    @objc.python_method
    def refresh(self, page_items, page, total_pages):
        for i, row in enumerate(self._rows):
            if i < len(page_items):
                item = page_items[i]
                disp = item["text"].replace('\n', ' ↵ ').replace('\t', '→')
                row._label.setStringValue_(disp)
                row._item = item
                row.setHidden_(False)
            else:
                row.setHidden_(True)
        self.pageLabel.setStringValue_(
            f"{page + 1} / {total_pages}" if total_pages else "—"
        )
        prev_on = page > 0
        next_on = page < total_pages - 1
        self.prevBtn._btn.setEnabled_(prev_on)
        self.nextBtn._btn.setEnabled_(next_on)
        self.prevBtn._lbl.setTextColor_(C_TEXT if prev_on else C_MUTED)
        self.nextBtn._lbl.setTextColor_(C_TEXT if next_on else C_MUTED)


# ── App Delegate ──────────────────────────────────────────────────────────────

class AppDelegate(NSObject):

    def applicationDidFinishLaunching_(self, notification):
        NSApp.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        self._buildMenu()
        self._buildStatusBar()
        self._buildPopover()

        self._history    = load_history()
        self._filtered   = []
        self._page       = 0
        self._page_items = []
        self._last_clip  = ""
        self._last_cc    = NSPasteboard.generalPasteboard().changeCount()

        self._do_refresh("")

        self.timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.5, self, "pollClipboard:", None, True
        )

    def _buildMenu(self):
        m  = NSMenu.alloc().init()
        ai = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("", None, "")
        am = NSMenu.alloc().init()
        am.addItemWithTitle_action_keyEquivalent_("Quit", "terminate:", "q")
        ai.setSubmenu_(am)
        m.addItem_(ai)
        NSApp.setMainMenu_(m)

    def _buildStatusBar(self):
        from AppKit import NSImage
        self.statusBar  = NSStatusBar.systemStatusBar()
        self.statusItem = self.statusBar.statusItemWithLength_(-1)
        b = self.statusItem.button()
        img = NSImage.imageWithSystemSymbolName_accessibilityDescription_("paperclip", None)
        if img:
            img.setTemplate_(True)
            b.setImage_(img)
        else:
            b.setTitle_("📎")
        b.setTarget_(self)
        b.setAction_("togglePopover:")

    def _buildPopover(self):
        self.vc = ClipViewController.alloc().init()
        self.vc.loadView()
        self.vc.searchField.setDelegate_(self)
        self.vc.prevBtn._btn.setTarget_(self)
        self.vc.prevBtn._btn.setAction_("prevPage:")
        self.vc.nextBtn._btn.setTarget_(self)
        self.vc.nextBtn._btn.setAction_("nextPage:")
        delegate = self
        for i, row in enumerate(self.vc._rows):
            def make_handler(idx=i):
                def handler():
                    delegate._handle_row_click(idx)
                return handler
            row._on_click = make_handler()

        self.popover = NSPopover.alloc().init()
        self.popover.setContentSize_(NSMakeSize(W, H))
        self.popover.setContentViewController_(self.vc)
        self.popover.setBehavior_(POPOVER_TRANSIENT)
        self.popover.setAnimates_(True)

    def togglePopover_(self, sender):
        if self.popover.isShown():
            self.popover.close()
        else:
            self._do_refresh(self.vc.searchField.stringValue())
            b = self.statusItem.button()
            self.popover.showRelativeToRect_ofView_preferredEdge_(
                b.bounds(), b, NSRectEdgeMaxY
            )
            NSApp.activateIgnoringOtherApps_(True)
            self.vc.searchField.window().makeFirstResponder_(self.vc.searchField)

    def pollClipboard_(self, timer):
        pb = NSPasteboard.generalPasteboard()
        cc = pb.changeCount()
        if cc == self._last_cc:
            return
        self._last_cc = cc
        text = pb.stringForType_(NSPasteboardTypeString)
        if not text:
            return
        text = text.strip()
        if not text or text == self._last_clip:
            return
        self._add_item(text)

    @objc.python_method
    def _add_item(self, text):
        self._last_clip = text
        self._history = [i for i in self._history if i["text"] != text]
        self._history.insert(0, {"text": text})
        if len(self._history) > 500:
            self._history = self._history[:500]
        save_history(self._history)
        if self.popover.isShown():
            self._do_refresh(self.vc.searchField.stringValue())

    @objc.python_method
    def _do_refresh(self, query=""):
        q = (query or "").strip().lower()
        self._filtered = (
            [i for i in self._history if q in i["text"].lower()] if q
            else list(self._history)
        )
        n     = len(self._filtered)
        pages = max(1, (n + PAGE_SIZE - 1) // PAGE_SIZE)
        self._page = min(self._page, max(0, pages - 1))
        s = self._page * PAGE_SIZE
        self._page_items = self._filtered[s:s + PAGE_SIZE]
        self.vc.refresh(self._page_items, self._page, pages)

    @objc.python_method
    def _handle_row_click(self, idx):
        if 0 <= idx < len(self._page_items):
            text = self._page_items[idx]["text"]
            pb   = NSPasteboard.generalPasteboard()
            pb.clearContents()
            pb.setString_forType_(text, NSPasteboardTypeString)
            self._last_cc   = pb.changeCount()
            self._last_clip = text
            self._history = [i for i in self._history if i["text"] != text]
            self._history.insert(0, {"text": text})
            save_history(self._history)
            self.popover.close()

    def prevPage_(self, sender):
        if self._page > 0:
            self._page -= 1
            self._do_refresh(self.vc.searchField.stringValue())

    def nextPage_(self, sender):
        n     = len(self._filtered)
        pages = max(1, (n + PAGE_SIZE - 1) // PAGE_SIZE)
        if self._page < pages - 1:
            self._page += 1
            self._do_refresh(self.vc.searchField.stringValue())

    def controlTextDidChange_(self, notification):
        self._page = 0
        self._do_refresh(notification.object().stringValue())

    def applicationShouldTerminate_(self, sender):
        save_history(self._history)
        return True


if __name__ == "__main__":
    app = NSApplication.sharedApplication()
    delegate = AppDelegate.alloc().init()
    app.setDelegate_(delegate)
    app.run()
