#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#include <stdbool.h>

static const NSInteger MaxNoticeCharacters = 512;

static int64_t resetFromBanner(NSString *text, NSDate *now, NSCalendar *calendar) {
    if (text.length > MaxNoticeCharacters ||
        [text rangeOfString:@"you are out of free messages" options:NSCaseInsensitiveSearch].location == NSNotFound)
        return 0;

    NSRegularExpression *clock = [NSRegularExpression
        regularExpressionWithPattern:@"\\buntil\\s+([0-9]{1,2}):([0-9]{2})(?:\\s*([ap]m)\\b)?\\s*$"
        options:NSRegularExpressionCaseInsensitive error:NULL];
    NSTextCheckingResult *match = [clock firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];
    if (!match) return 0;

    NSInteger hour = [[text substringWithRange:[match rangeAtIndex:1]] integerValue];
    NSInteger minute = [[text substringWithRange:[match rangeAtIndex:2]] integerValue];
    NSRange meridiem = [match rangeAtIndex:3];
    if (meridiem.location != NSNotFound) {
        if (hour < 1 || hour > 12) return 0;
        hour = hour % 12 + ([[text substringWithRange:meridiem] caseInsensitiveCompare:@"pm"] == NSOrderedSame ? 12 : 0);
    }
    if (hour > 23 || minute > 59) return 0;
    NSDateComponents *parts = [NSDateComponents new];
    parts.hour = hour;
    parts.minute = minute;
    parts.second = 0;
    NSDate *next = [calendar nextDateAfterDate:now matchingComponents:parts options:NSCalendarMatchStrictly];
    if (!next || [next timeIntervalSinceDate:now] > 5 * 3600 + 60) return 0;
    return (int64_t)next.timeIntervalSince1970;
}

static id attribute(AXUIElementRef element, CFStringRef name) {
    CFTypeRef value = NULL;
    return AXUIElementCopyAttributeValue(element, name, &value) == kAXErrorSuccess
        ? CFBridgingRelease(value) : nil;
}

static NSString *textAttribute(AXUIElementRef element, CFStringRef name) {
    id value = attribute(element, name);
    return [value isKindOfClass:NSString.class] ? value : @"";
}

static AXUIElementRef elementOf(id object) {
    CFTypeRef ref = (__bridge CFTypeRef)object;
    return ref && CFGetTypeID(ref) == AXUIElementGetTypeID() ? (AXUIElementRef)ref : NULL;
}

static NSArray *children(AXUIElementRef element) {
    id value = attribute(element, kAXChildrenAttribute);
    return [value isKindOfClass:NSArray.class] ? value : @[];
}

static NSURL *linkURL(AXUIElementRef element) {
    id value = attribute(element, kAXURLAttribute);
    if ([value isKindOfClass:NSURL.class]) return value;
    return [value isKindOfClass:NSString.class] ? [NSURL URLWithString:value] : nil;
}

static BOOL isLimitHelpLink(NSURL *url) {
    return [url.scheme isEqualToString:@"https"] && [url.host isEqualToString:@"support.claude.com"] &&
        [url.path isEqualToString:@"/articles/11647753-understanding-usage-and-length-limits"];
}

static BOOL containsComposer(AXUIElementRef element, NSUInteger depth, NSUInteger *budget) {
    if (!element || !*budget) return NO;
    --*budget;
    NSString *role = textAttribute(element, kAXRoleAttribute);
    if ([role isEqualToString:@"AXTextArea"]) {
        NSString *label = textAttribute(element, kAXDescriptionAttribute);
        NSString *title = textAttribute(element, kAXTitleAttribute);
        return [label isEqualToString:@"Write your prompt to Claude"] ||
            [title isEqualToString:@"Write your prompt to Claude"];
    }
    if (!depth || ![role isEqualToString:@"AXGroup"]) return NO;
    for (id child in children(element).reverseObjectEnumerator) {
        if (containsComposer(elementOf(child), depth - 1, budget)) return YES;
        if (!*budget) break;
    }
    return NO;
}

static int64_t readBanner(AXUIElementRef link, NSDate *now) {
    AXUIElementRef parent;
    id owner = attribute(link, kAXParentAttribute);
    if (!(parent = elementOf(owner))) return 0;
    NSArray *siblings = children(parent);
    if (siblings.count > 10) return 0;
    BOOL providerUpgrade = NO;
    NSMutableArray<NSString *> *parts = [NSMutableArray array];
    for (id sibling in siblings) {
        AXUIElementRef element = elementOf(sibling);
        if (!element) continue;
        NSString *role = textAttribute(element, kAXRoleAttribute);
        if ([role isEqualToString:@"AXLink"]) {
            NSURL *url = linkURL(element);
            if ([url.scheme isEqualToString:@"https"] && [url.host isEqualToString:@"claude.ai"] &&
                [url.path isEqualToString:@"/upgrade"] && [url.query containsString:@"from=ratelimit"])
                providerUpgrade = YES;
            if (isLimitHelpLink(url)) [parts addObject:@"messages"];
        } else if ([role isEqualToString:@"AXStaticText"]) {
            NSString *value = textAttribute(element, kAXValueAttribute);
            if (value.length == 0) value = textAttribute(element, kAXTitleAttribute);
            if (value.length <= MaxNoticeCharacters) [parts addObject:value];
        }
    }
    if (!providerUpgrade) return 0;
    int64_t until = resetFromBanner([parts componentsJoinedByString:@" "], now, NSCalendar.currentCalendar);
    if (!until) return 0;

    // The real banner is next to the composer at the bottom of the chat.
    id container = attribute(parent, kAXParentAttribute);
    AXUIElementRef group = elementOf(container);
    if (!group) return 0;
    NSArray *controls = children(group);
    if (controls.count > 12) return 0;
    NSUInteger budget = 20;
    for (id item in controls.reverseObjectEnumerator) {
        AXUIElementRef sibling = elementOf(item);
        if (sibling && !CFEqual(sibling, parent) && containsComposer(sibling, 3, &budget)) return until;
    }
    return 0;
}

// Only return a timestamp from Claude's visible limit banner. Traverse roles and
// link targets first, leaving message text and other window contents unread.
int64_t motchi_claude_free_until(void) {
    @autoreleasepool {
        if (!AXIsProcessTrusted()) return 0;
        NSRunningApplication *claude = [NSRunningApplication
            runningApplicationsWithBundleIdentifier:@"com.anthropic.claudefordesktop"].firstObject;
        if (!claude || claude.hidden) return 0;
        AXUIElementRef app = AXUIElementCreateApplication(claude.processIdentifier);
        AXUIElementSetMessagingTimeout(app, 0.15f);
        id window = attribute(app, kAXFocusedWindowAttribute) ?: attribute(app, kAXMainWindowAttribute);
        CFRelease(app);
        if (!elementOf(window)) return 0;
        NSMutableArray *pending = [NSMutableArray arrayWithObject:window];
        NSTimeInterval deadline = NSProcessInfo.processInfo.systemUptime + 0.65;
        NSDate *now = NSDate.date;
        for (NSUInteger visited = 0; pending.count && visited < 350 &&
             NSProcessInfo.processInfo.systemUptime < deadline; visited++) {
            id item = pending.lastObject;
            [pending removeLastObject];
            AXUIElementRef element = elementOf(item);
            if (!element) continue;
            NSString *role = textAttribute(element, kAXRoleAttribute);
            if ([role isEqualToString:@"AXLink"] && isLimitHelpLink(linkURL(element))) {
                int64_t until = readBanner(element, now);
                if (until) return until;
            }
            if ([role isEqualToString:@"AXStaticText"] || [role isEqualToString:@"AXTextArea"]) continue;
            NSArray *items = children(element);
            NSUInteger start = items.count > 120 ? items.count - 120 : 0;
            for (NSUInteger i = start; i < items.count; i++) [pending addObject:items[i]];
        }
        return 0;
    }
}

#ifdef MOTCHI_TEST_CLAUDE_NOTICE
#include <assert.h>
int main(void) {
    @autoreleasepool {
        NSCalendar *calendar = [[NSCalendar alloc] initWithCalendarIdentifier:NSCalendarIdentifierGregorian];
        calendar.timeZone = [NSTimeZone timeZoneWithName:@"Asia/Shanghai"];
        NSISO8601DateFormatter *format = [NSISO8601DateFormatter new];
        NSDate *now = [format dateFromString:@"2026-11-22T18:20:32+08:00"];
        NSDate *reset = [format dateFromString:@"2026-11-22T20:50:00+08:00"];
        assert(now && reset);
        assert(resetFromBanner(@"You are out of free messages until 8:50 PM", now, calendar) == (int64_t)reset.timeIntervalSince1970);
        assert(resetFromBanner(@"You are out of free messages until 20:50", now, calendar) == (int64_t)reset.timeIntervalSince1970);
        assert(resetFromBanner(@"You are out of free messages until 5:50 PM", now, calendar) == 0);
        assert(resetFromBanner(@"Claude is down until 8:50 PM", now, calendar) == 0);
        assert(resetFromBanner(@"You are out of free messages until 8:70 PM", now, calendar) == 0);
        NSDate *late = [format dateFromString:@"2026-11-22T23:59:00+08:00"];
        NSDate *midnight = [format dateFromString:@"2026-11-23T00:50:00+08:00"];
        assert(late && midnight);
        assert(resetFromBanner(@"You are out of free messages until 12:50 AM", late, calendar) == (int64_t)midnight.timeIntervalSince1970);
    }
}
#endif

void motchi_configure_bubble_window(void *ns_window_ptr) {
    if (!ns_window_ptr) return;
    NSWindow *window = (__bridge NSWindow *)ns_window_ptr;
    [window setOpaque:NO];
    [window setBackgroundColor:[NSColor clearColor]];
    [window setHasShadow:YES];
    [window setLevel:NSStatusWindowLevel + 1];
    NSWindowCollectionBehavior behavior =
        NSWindowCollectionBehaviorCanJoinAllSpaces |
        NSWindowCollectionBehaviorFullScreenAuxiliary |
        NSWindowCollectionBehaviorStationary |
        NSWindowCollectionBehaviorIgnoresCycle;
    if (@available(macOS 13.0, *)) {
        behavior |= NSWindowCollectionBehaviorCanJoinAllApplications;
    }
    [window setCollectionBehavior:behavior];
    [window setHidesOnDeactivate:NO];
    NSView *content = window.contentView;
    if (content) {
        content.wantsLayer = YES;
        content.layer.cornerRadius = 26.0;
        content.layer.masksToBounds = YES;
        if (@available(macOS 10.15, *)) {
            content.layer.cornerCurve = kCACornerCurveContinuous;
        }
    }
}

void motchi_update_bubble_glass(void *ns_window_ptr, bool is_light, bool use_vibrancy) {
    if (!ns_window_ptr) return;
    NSWindow *window = (__bridge NSWindow *)ns_window_ptr;
    NSView *content = window.contentView;
    if (!content) return;
    content.wantsLayer = YES;
    content.layer.cornerRadius = 26.0;
    content.layer.masksToBounds = YES;
    NSVisualEffectView *glass = nil;
    for (NSView *sub in content.subviews) {
        if ([sub isKindOfClass:[NSVisualEffectView class]] && [sub.identifier isEqualToString:@"motchi-liquid-glass"]) {
            glass = (NSVisualEffectView *)sub;
            break;
        }
    }
    if (!glass) {
        glass = [[NSVisualEffectView alloc] initWithFrame:content.bounds];
        glass.identifier = @"motchi-liquid-glass";
        glass.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
        glass.blendingMode = NSVisualEffectBlendingModeBehindWindow;
        glass.state = NSVisualEffectStateActive;
        glass.wantsLayer = YES;
        glass.layer.cornerRadius = 26.0;
        glass.layer.masksToBounds = YES;
        if (@available(macOS 10.15, *)) {
            glass.layer.cornerCurve = kCACornerCurveContinuous;
        }
        [content addSubview:glass positioned:NSWindowBelow relativeTo:nil];
    }
    glass.frame = content.bounds;
    glass.material = is_light ? NSVisualEffectMaterialPopover : NSVisualEffectMaterialHUDWindow;
    glass.appearance = [NSAppearance appearanceNamed:(is_light ? NSAppearanceNameVibrantLight : NSAppearanceNameVibrantDark)];
    glass.hidden = !use_vibrancy;
    [window invalidateShadow];
}

void motchi_invalidate_bubble_shadow(void *ns_window_ptr) {
    if (!ns_window_ptr) return;
    NSWindow *window = (__bridge NSWindow *)ns_window_ptr;
    [window invalidateShadow];
}

void motchi_order_bubble_front_no_focus(void *ns_window_ptr) {
    if (!ns_window_ptr) return;
    NSWindow *window = (__bridge NSWindow *)ns_window_ptr;
    [window orderFrontRegardless];
    [window invalidateShadow];
}

bool motchi_window_has_attached_sheet(void *ns_window_ptr) {
    if (!ns_window_ptr) return false;
    NSWindow *window = (__bridge NSWindow *)ns_window_ptr;
    return window.attachedSheet != nil;
}
