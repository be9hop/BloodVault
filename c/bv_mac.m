// AppKit runs on the window thread. The hot key handler only signals that
// thread. In particular it never enters a modal loop while dispatching a key.
#import <AppKit/AppKit.h>
#import <Carbon/Carbon.h>

static EventHotKeyRef captureKey;
static EventHandlerRef handler;
static BOOL requested;
static NSString *draft;
static NSRunningApplication *previousApp;
static NSString *const preference = @"BloodVaultGlobalCapture";

int32_t bv_mac_light(void) {
    @autoreleasepool {
        NSAppearance *appearance = NSApp.effectiveAppearance;
        NSAppearanceName best = [appearance bestMatchFromAppearancesWithNames:
            @[NSAppearanceNameAqua, NSAppearanceNameDarkAqua]];
        return [best isEqualToString:NSAppearanceNameAqua];
    }
}

static OSStatus captureEvent(EventHandlerCallRef next, EventRef event, void *context) {
    EventHotKeyID id;
    if (GetEventParameter(event, kEventParamDirectObject, typeEventHotKeyID,
                          NULL, sizeof(id), NULL, &id) != noErr ||
        id.signature != 'BVQC' || id.id != 1) return eventNotHandledErr;
    requested = YES;
    return noErr;
}

// -1 restores the preference, 0/1 change it, 2 unregisters on exit.
// A registration conflict must not silently claim another app's shortcut.
int32_t bv_mac_shortcut(int32_t action) {
    @autoreleasepool {
        NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
        BOOL enable = action == -1 ? [defaults boolForKey:preference] : action == 1;
        if (enable && !captureKey) {
            EventTypeSpec event = { kEventClassKeyboard, kEventHotKeyPressed };
            if (!handler && InstallApplicationEventHandler(captureEvent, 1, &event,
                    NULL, &handler) != noErr) return -1;
            EventHotKeyID key = { 'BVQC', 1 };
            if (RegisterEventHotKey(kVK_Space, cmdKey | shiftKey, key,
                    GetApplicationEventTarget(), 0, &captureKey) != noErr) return -1;
        } else if (!enable && captureKey) {
            if (UnregisterEventHotKey(captureKey) != noErr) return -1;
            captureKey = NULL;
            requested = NO;
        }
        if (action == 0 || action == 1) [defaults setBool:enable forKey:preference];
        if (action == 2 && handler) {
            RemoveEventHandler(handler);
            handler = NULL;
        }
        return enable ? 1 : 0;
    }
}

int32_t bv_mac_requested(void) {
    BOOL pending = requested;
    requested = NO;
    return pending;
}

static NSString *stringOf(const uint8_t *bytes, size_t count) {
    return count ? [[NSString alloc] initWithBytes:bytes length:count encoding:NSUTF8StringEncoding] : @"";
}

// Retain the text until Blood confirms a successful write. On failure the
// next prompt shows the error and leaves the draft editable.
uint64_t bv_mac_prompt(const uint8_t *folder, size_t count, const uint8_t *error, size_t length) {
    @autoreleasepool {
        if (!previousApp && !NSApp.active) previousApp = NSWorkspace.sharedWorkspace.frontmostApplication;
        [NSApp activateIgnoringOtherApps:YES];
        NSAlert *alert = [[NSAlert alloc] init];
        alert.messageText = @"Quick Capture";
        alert.informativeText = length ? stringOf(error, length) :
            [NSString stringWithFormat:@"Save a new note in %@/Inbox", stringOf(folder, count)];
        NSScrollView *scroll = [[NSScrollView alloc] initWithFrame:NSMakeRect(0, 0, 414, 148)];
        scroll.hasVerticalScroller = YES;
        scroll.borderType = NSBezelBorder;
        NSTextView *editor = [[NSTextView alloc] initWithFrame:NSMakeRect(0, 0, scroll.contentSize.width, 148)];
        editor.richText = NO;
        editor.font = [NSFont systemFontOfSize:15];
        editor.textContainerInset = NSMakeSize(7, 8);
        editor.automaticQuoteSubstitutionEnabled = NO;
        editor.automaticDashSubstitutionEnabled = NO;
        editor.string = draft ?: @"";
        editor.allowsUndo = YES;
        editor.verticallyResizable = YES;
        editor.autoresizingMask = NSViewWidthSizable;
        editor.textContainer.widthTracksTextView = YES;
        scroll.documentView = editor;
        alert.accessoryView = scroll;
        NSButton *save = [alert addButtonWithTitle:@"Save to Inbox"];
        NSButton *cancel = [alert addButtonWithTitle:@"Cancel"];
        alert.window.initialFirstResponder = editor;
        save.keyEquivalent = @"\r";
        save.keyEquivalentModifierMask = NSEventModifierFlagCommand;
        cancel.keyEquivalent = @"\e";
        [alert.window makeFirstResponder:editor];
        [editor setSelectedRange:NSMakeRange(editor.string.length, 0)];
        // Scope key handling to this dialog. NSAlert may reset its default
        // Return binding when it lays out the accessory view.
        id keys = [NSEvent addLocalMonitorForEventsMatchingMask:NSEventMaskKeyDown handler:^NSEvent *(NSEvent *e) {
            if (e.window != alert.window || editor.hasMarkedText) return e;
            NSEventModifierFlags mods = e.modifierFlags & (NSEventModifierFlagCommand |
                NSEventModifierFlagControl | NSEventModifierFlagOption | NSEventModifierFlagShift);
            if (e.keyCode == kVK_Return && mods == NSEventModifierFlagCommand) {
                [save performClick:nil];
                return nil;
            }
            if (e.keyCode == kVK_Escape && !mods) {
                [cancel performClick:nil];
                return nil;
            }
            if (e.keyCode == kVK_Return && !mods && alert.window.firstResponder == editor) {
                [editor insertNewline:nil];
                return nil;
            }
            return e;
        }];
        NSModalResponse answer = [alert runModal];
        [NSEvent removeMonitor:keys];
        requested = NO;
        if (answer != NSAlertFirstButtonReturn) return 0;
        draft = [editor.string copy];
        // Zero indicates Cancel. Return length + 1 to keep empty drafts editable.
        return [draft lengthOfBytesUsingEncoding:NSUTF8StringEncoding] + 1;
    }
}

uint64_t bv_mac_read(uint8_t *output, size_t cap) {
    @autoreleasepool {
        NSData *data = [draft dataUsingEncoding:NSUTF8StringEncoding];
        if (data.length > cap) return 0;
        if (data.length) memcpy(output, data.bytes, data.length);
        return data.length;
    }
}

void bv_mac_finish(void) {
    @autoreleasepool {
        draft = nil;
        [previousApp activateWithOptions:0];
        previousApp = nil;
    }
}
