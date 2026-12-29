// Run in a logged-in Mac session. The test opens and dismisses two native dialogs.
// xcrun clang -fobjc-arc -I c -framework AppKit -framework Carbon tools/test_capture_macos.m -o .blood/test-capture
#import "bv_mac.m"
#include <assert.h>
#include <unistd.h>

static void respond(NSString *expected, NSString *value) {
    NSTimer *timer = [NSTimer timerWithTimeInterval:0.25 repeats:NO block:^(NSTimer *t) {
        NSWindow *window = NSApp.modalWindow;
        assert(window && [window.firstResponder isKindOfClass:NSTextView.class]);
        NSTextView *view = (NSTextView *)window.firstResponder;
        assert([view.string isEqualToString:expected]);
        if (value) view.string = value;
        NSString *key = value ? @"\r" : @"\e";
        NSEvent *e = [NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint
            modifierFlags:value ? NSEventModifierFlagCommand : 0 timestamp:0
            windowNumber:window.windowNumber context:nil characters:key charactersIgnoringModifiers:key
            isARepeat:NO keyCode:value ? kVK_Return : kVK_Escape];
        [NSApp postEvent:e atStart:NO];
        if (value) {
            NSEvent *newline = [NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:0
                timestamp:0 windowNumber:window.windowNumber context:nil characters:@"\r"
                charactersIgnoringModifiers:@"\r" isARepeat:NO keyCode:kVK_Return];
            [NSApp postEvent:newline atStart:YES];
        }
    }];
    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSModalPanelRunLoopMode];
}

int main(void) {
    alarm(15);
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        [NSApp finishLaunching];
        // Use a process-only default. Do not change the app's preference or
        // send system-wide keyboard events to other applications.
        [NSUserDefaults.standardUserDefaults registerDefaults:@{ preference: @YES }];
        int32_t registered = bv_mac_shortcut(-1);
        if (registered == 1) {
            EventRef event;
            assert(CreateEvent(NULL, kEventClassKeyboard, kEventHotKeyPressed, 0,
                               kEventAttributeNone, &event) == noErr);
            EventHotKeyID key = { 'BVQC', 1 };
            assert(SetEventParameter(event, kEventParamDirectObject, typeEventHotKeyID,
                                     sizeof(key), &key) == noErr);
            assert(SendEventToEventTarget(event, GetApplicationEventTarget()) == noErr);
            ReleaseEvent(event);
            assert(bv_mac_requested() && !bv_mac_requested());
            puts("Shortcut registration and event dispatch passed");
        } else {
            assert(registered < 0 && !captureKey);
            puts("Shortcut unavailable, skipped dispatch test");
        }
        assert(bv_mac_shortcut(2) == 0 && !captureKey && !handler);
        NSApp.appearance = [NSAppearance appearanceNamed:NSAppearanceNameAqua];
        assert(bv_mac_light() == 1);
        NSApp.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
        assert(bv_mac_light() == 0);
        NSString *str = @"Capture ✓\n[[Home]]";
        respond(@"", str);
        str = [str stringByAppendingString:@"\n"];
        uint64_t size = bv_mac_prompt((uint8_t *)"Test", 4, NULL, 0);
        assert(size == strlen(str.UTF8String) + 1);
        uint8_t buf[128] = {0};
        assert(bv_mac_read(buf, sizeof buf) == size - 1 && !strcmp((char *)buf,str.UTF8String));
        respond(str, nil);
        assert(bv_mac_prompt((uint8_t *)"Test", 4, (uint8_t *)"Retry", 5) == 0);
        bv_mac_finish();
        assert(!draft);
        puts("Mac appearance, prompt focus, Command-Return, UTF-8, retry and Escape passed");
    }
}
