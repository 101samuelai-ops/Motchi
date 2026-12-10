import AppKit
import QuartzCore
import WebKit
import AVFoundation
import Darwin

struct Task: Decodable { let id: String; let title: String; let done: Bool }
struct Project: Decodable { let name: String; let tasks: [Task] }
struct Receipt: Codable { let taskIDs: [String]? }
final class BridgeLineDecoder {
    private var pending = Data()
    func append(_ data: Data) -> [[String: Any]] {
        var result = [[String: Any]](), start = data.startIndex
        // Scan only newly received bytes. Rescanning a large partial snapshot
        // on every pipe read stalled the UI before queued wake events arrived.
        while let range = data.range(of: Data([10]), in: start..<data.endIndex) {
            pending.append(data[start..<range.lowerBound])
            if let value = (try? JSONSerialization.jsonObject(with: pending)) as? [String: Any] { result.append(value) }
            pending.removeAll(keepingCapacity: true)
            start = range.upperBound
        }
        pending.append(data[start..<data.endIndex])
        return result
    }
}
enum AnnouncementTiming {
    static let lifetime: TimeInterval = 1.5
    static let fade: TimeInterval = 0.2
    static func fadeStart(lifetime: TimeInterval) -> TimeInterval { max(0, lifetime - fade) }
}
func trackingFrame(in area: NSRect) -> NSRect {
    let size = NSSize(width: min(440, area.width), height: min(195, area.height))
    return NSRect(x: area.maxX - size.width, y: area.maxY - size.height, width: size.width, height: size.height)
}
func presentsVoice(_ event: [String: Any], attention: Bool, visible: Bool) -> Bool {
    if visible || event["dismissed"] as? Bool == true || event["audioOnly"] as? Bool == true { return false }
    let wake = event["ready"] as? Bool == true && event["followup"] as? Bool != true
    return wake
}
func acceptsVoiceEvent(_ event: [String:Any], visible: Bool, dismissed: Set<String>) -> Bool {
    if let turn = event["turnId"] as? String, dismissed.contains(turn) { return false }
    return visible || presentsVoice(event, attention:false, visible:false)
}
func acceptsConversationRequest(_ request: [String:Any], catalog: [[String:Any]]) -> Bool {
    // General conversation and local navigation work before project discovery.
    // Exact agent replies, explanations and approvals still require their owner.
    if request["action"] as? String == "ask", request["conversationScope"] as? String == "open",
       request["_questionExplanation"] as? Bool != true,
       request["approvalId"] == nil, request["questionId"] == nil { return true }
    guard let selection = request["selection"] as? String else { return false }
    return catalog.contains { $0["id"] as? String == selection }
}
func needsUserResponse(_ item: [String:Any]) -> Bool {
    !((item["questions"] as? [[String:Any]] ?? []) + (item["approvals"] as? [[String:Any]] ?? [])).isEmpty
}
func presentsHudNotice(_ notice: [String:Any], now: TimeInterval) -> Bool {
    guard notice["islandAlert"] as? Bool != false, let at = notice["at"] as? Double, at.isFinite else { return false }
    return now >= at && now - at < 120
}
// Notification policy names projects as well as entries. Only a fresh question or
// approval may open the conversation; a review in the same project must not.
struct AttentionPresentation {
    var presented = Set<String>()
    static func requests(_ snapshot: [String:Any], selection: String? = nil) -> [[String:Any]] {
        let inbox = snapshot["attentionInbox"] as? [String:Any] ?? [:]
        let items = snapshot["items"] as? [[String:Any]] ?? []
        return (inbox["entries"] as? [[String:Any]] ?? []).filter { row in
            let kind = row["kind"] as? String ?? ""
            let current = items.contains { item in
                item["id"] as? String == row["selection"] as? String &&
                (item[kind + "s"] as? [[String:Any]] ?? []).contains { $0["id"] as? String == row["sourceId"] as? String }
            }
            return current && ["question", "approval"].contains(kind) &&
            (row["resolvedAt"] == nil || row["resolvedAt"] is NSNull) &&
            (selection == nil || row["selection"] as? String == selection)
        }
    }
    mutating func next(_ snapshot: [String:Any]) -> (selection: String, ids: [String])? {
        let policy = snapshot["notifications"] as? [String:Any] ?? [:]
        let ready = Set(policy["entryIds"] as? [String] ?? [])
        let requests = Self.requests(snapshot).filter { row in
            guard let id = row["id"] as? String else { return false }
            return ready.contains(id) && !presented.contains(id) && row["dismissed"] as? Bool != true &&
                (row["notifiedAt"] == nil || row["notifiedAt"] is NSNull)
        }
        guard let selection = requests.first?["selection"] as? String else { return nil }
        let ids = requests.filter { $0["selection"] as? String == selection }.compactMap { $0["id"] as? String }
        presented.formUnion(ids) // Suppress queued snapshots before the bridge acknowledges.
        return (selection, ids)
    }
    mutating func dismiss(_ snapshot: [String:Any], selection: String) -> [String] {
        let ids = Self.requests(snapshot, selection:selection).compactMap { $0["id"] as? String }
        presented.formUnion(ids)
        return ids
    }
}
func noticePayload(_ item: [String:Any], kind: String, text: String? = nil) -> [String:Any] {
    let reply=item["agentReply"] as? [String:Any] ?? [:],activity=item["activity"] as? [String:Any] ?? [:]
    let source=item["agentSource"] as? String ?? (item["threadId"] is String || item["managedCodex"] as? Bool == true ? "codex" : "motchi")
    let name=item["agentName"] as? String ?? (source == "codex" ? "Codex" : source == "motchi" ? "Motchi" : source)
    let title=item["title"] as? String ?? "this task"
    let fallback=kind == "monitor" ? "Motchi is monitoring \(title)" : kind == "checklist" ? "All recorded checklist tasks are checked. Review the result when you’re ready." : kind == "update" ? "There is a project update to review." : "The agent finished its turn. Its reply is ready in Motchi."
    let message=text ?? (kind == "monitor" ? fallback : nil) ?? (reply["text"] as? String) ?? (activity["notes"] as? [String])?.last ?? fallback
    return ["id":UUID().uuidString,"selection":item["id"] as? String ?? "","agentSource":source,"agentName":name,
        "title":kind == "complete" ? "\(title) · task turn is finished" : title,"message":String(message.prefix(280)),"kind":kind]
}
func voicePlaybackSpeed(_ value: Any?) -> Float {
    guard let number = value as? NSNumber, CFGetTypeID(number) != CFBooleanGetTypeID() else { return 1 }
    let rate = number.floatValue
    return rate.isFinite && rate >= 0.75 && rate <= 1.5 ? rate : 1
}
func configureVoiceSpeed(_ player: AVAudioPlayer, speed: Float) {
    player.enableRate = true
    if player.rate != speed { player.rate = speed }
}
struct AnswerDelivery {
    struct Request { let selection: String; var dismissed = false }
    var requests: [String: Request] = [:]
    mutating func begin(id: String, selection: String) { requests[id] = Request(selection: selection) }
    mutating func dismiss() { for id in Array(requests.keys) { requests[id]?.dismissed = true } }
    mutating func finish(id: String, selection: String) -> Bool {
        guard let request = requests[id], request.selection == selection else { return false }
        requests.removeValue(forKey: id)
        return request.dismissed
    }
}
let launchConfiguration: [String: Any] = {
    guard let url = Bundle.main.url(forResource: "launch", withExtension: "json"), let data = try? Data(contentsOf: url),
          let values = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return [:] }
    return values
}()
func option(_ name: String, fallback: String = "") -> String {
    if let index = CommandLine.arguments.firstIndex(of: name), index + 1 < CommandLine.arguments.count { return CommandLine.arguments[index + 1] }
    return launchConfiguration[name] as? String ?? fallback
}
func flag(_ name: String) -> Bool { CommandLine.arguments.contains(name) || launchConfiguration[name] as? Bool == true }
func output(_ message: String) {
    print(message); fflush(stdout)
    let log = option("--log")
    if !log.isEmpty, let data = (message + "\n").data(using: .utf8) {
        try? FileManager.default.createDirectory(at: URL(fileURLWithPath: log).deletingLastPathComponent(), withIntermediateDirectories: true)
        if !FileManager.default.fileExists(atPath: log) { FileManager.default.createFile(atPath: log, contents: nil) }
        if let file = FileHandle(forWritingAtPath: log) { file.seekToEndOfFile(); file.write(data); try? file.close() }
    }
}

// Vector artwork is shared by the live animation and exported previews.
enum Puppy {
    static let ink = NSColor(calibratedRed: 0.31, green: 0.23, blue: 0.18, alpha: 1)
    static let cream = NSColor(calibratedRed: 1, green: 0.93, blue: 0.77, alpha: 1)
    static let gold = NSColor(calibratedRed: 0.76, green: 0.51, blue: 0.29, alpha: 1)
    static let pink = NSColor(calibratedRed: 0.97, green: 0.69, blue: 0.67, alpha: 1)
    static let green = NSColor(calibratedRed: 0.30, green: 0.58, blue: 0.45, alpha: 1)
    static func oval(_ rect: NSRect, _ color: NSColor, outline: Bool = false) {
        let path = NSBezierPath(ovalIn: rect); color.setFill(); path.fill()
        if outline { ink.setStroke(); path.lineWidth = 2.3; path.stroke() }
    }
    static func rounded(_ rect: NSRect, _ color: NSColor, radius: CGFloat = 8) {
        color.setFill(); NSBezierPath(roundedRect: rect, xRadius: radius, yRadius: radius).fill()
    }
    static func paw(_ x: CGFloat, _ y: CGFloat) {
        oval(NSRect(x: x, y: y, width: 27, height: 18), cream, outline: true)
        ink.withAlphaComponent(0.45).setStroke()
        let toes = NSBezierPath()
        for offset in [CGFloat(9), CGFloat(17)] { toes.move(to: NSPoint(x: x + offset, y: y + 3)); toes.line(to: NSPoint(x: x + offset, y: y + 8)) }
        toes.lineWidth = 1.3; toes.stroke()
    }
    static func draw() {
        oval(NSRect(x: 99, y: 28, width: 25, height: 51), gold, outline: true)
        oval(NSRect(x: 39, y: 15, width: 67, height: 79), cream, outline: true)
        oval(NSRect(x: 43, y: 27, width: 38, height: 46), .white.withAlphaComponent(0.4))
        paw(33, 10); paw(82, 10)
        oval(NSRect(x: 20, y: 62, width: 103, height: 83), cream, outline: true)
        oval(NSRect(x: 10, y: 87, width: 28, height: 58), gold, outline: true)
        oval(NSRect(x: 105, y: 87, width: 28, height: 58), gold, outline: true)
        oval(NSRect(x: 17, y: 96, width: 11, height: 37), pink.withAlphaComponent(0.45))
        oval(NSRect(x: 114, y: 96, width: 11, height: 37), pink.withAlphaComponent(0.45))
        oval(NSRect(x: 47, y: 69, width: 49, height: 28), .white.withAlphaComponent(0.65))
        // Large, bright eyes give the puppy an anime expression.
        for x in [CGFloat(43), CGFloat(85)] {
            oval(NSRect(x: x, y: 94, width: 17, height: 24), ink)
            oval(NSRect(x: x + 3, y: 106, width: 7, height: 8), .white)
            oval(NSRect(x: x + 10, y: 98, width: 3.5, height: 3.5), .white)
            oval(NSRect(x: x + 4, y: 95, width: 8, height: 4), gold.withAlphaComponent(0.8))
        }
        oval(NSRect(x: 28, y: 83, width: 18, height: 8), pink.withAlphaComponent(0.8))
        oval(NSRect(x: 99, y: 83, width: 18, height: 8), pink.withAlphaComponent(0.8))
        oval(NSRect(x: 65, y: 87, width: 14, height: 9), ink)
        oval(NSRect(x: 65, y: 72, width: 14, height: 14), pink)
        let smile = NSBezierPath()
        smile.move(to: NSPoint(x: 72, y: 86))
        smile.curve(to: NSPoint(x: 57, y: 81), controlPoint1: NSPoint(x: 68, y: 77), controlPoint2: NSPoint(x: 61, y: 77))
        smile.move(to: NSPoint(x: 72, y: 86))
        smile.curve(to: NSPoint(x: 87, y: 81), controlPoint1: NSPoint(x: 76, y: 77), controlPoint2: NSPoint(x: 83, y: 77))
        ink.setStroke(); smile.lineWidth = 2.4; smile.lineCapStyle = .round; smile.stroke()
        rounded(NSRect(x: 38, y: 56, width: 70, height: 12), green, radius: 6)
        rounded(NSRect(x: 91, y: 34, width: 12, height: 28), green, radius: 4)
    }
}

final class CompletionScene: NSView {
    var progress: CGFloat = 0
    var title: String
    var preview: Bool
    var anchor: NSPoint
    var upward: Bool
    init(frame: NSRect, title: String, preview: Bool, anchor: NSPoint, upward: Bool = true) {
        self.title = title; self.preview = preview; self.anchor = anchor; self.upward = upward
        super.init(frame: frame)
        setAccessibilityElement(true); setAccessibilityRole(.staticText)
        setAccessibilityLabel("\(preview ? "Preview: " : "")\(title) is done!")
    }
    required init?(coder: NSCoder) { fatalError("Not supported") }
    override func draw(_ dirtyRect: NSRect) {
        let p = min(max(progress, 0), 1)
        let baseY = upward ? anchor.y + 5 : anchor.y - 160
        let dogX = min(max(anchor.x - 71, 0), bounds.width - 143)
        let stage = NSRect(x: dogX, y: baseY, width: 143, height: 160)
        let context = NSGraphicsContext.current!.cgContext
        // A small opening stays at the real cursor position, anchoring the reveal.
        let portal = NSRect(x: anchor.x - 24, y: anchor.y - 3, width: 48, height: 9)
        Puppy.oval(portal, Puppy.green.withAlphaComponent(0.18 + 0.12 * (1 - p)))
        // Pause slightly at the head/paws before the body is pulled through.
        let reveal: CGFloat
        if p < 0.38 { reveal = p / 0.38 * 0.43 }
        else if p < 0.58 { reveal = 0.43 + (p - 0.38) / 0.20 * 0.07 }
        else { let t = (p - 0.58) / 0.42; reveal = 0.50 + (1 - pow(1 - t, 2)) * 0.50 }
        context.saveGState()
        context.clip(to: stage)
        context.translateBy(x: dogX, y: baseY + (upward ? -160 : 160) * (1 - reveal))
        Puppy.draw()
        context.restoreGState()
        if p > 0.25 && p < 0.94 {
            context.saveGState()
            context.setAlpha(min(1, (p - 0.25) / 0.10) * min(1, (0.94 - p) / 0.13))
            Puppy.paw(anchor.x - 33, anchor.y - 1)
            Puppy.paw(anchor.x + 7, anchor.y - 1)
            context.restoreGState()
        }
        let alpha = min(max((p - 0.84) / 0.16, 0), 1)
        guard alpha > 0 else { return }
        context.saveGState(); context.setAlpha(alpha)
        let bubbleWidth = min(CGFloat(268), bounds.width - 162)
        let right = dogX + 150 + bubbleWidth <= bounds.width
        let bubbleX = right ? dogX + 150 : max(0, dogX - bubbleWidth - 7)
        let bubbleY = min(max(baseY + 45, 12), bounds.height - 120)
        let bubble = NSRect(x: bubbleX, y: bubbleY, width: bubbleWidth, height: 112)
        let path = NSBezierPath(roundedRect: bubble, xRadius: 18, yRadius: 18)
        NSColor(calibratedRed: 1, green: 0.99, blue: 0.95, alpha: 1).setFill(); path.fill()
        Puppy.green.withAlphaComponent(0.25).setStroke(); path.lineWidth = 1; path.stroke()
        let tag = preview ? "PREVIEW · PROJECT COMPLETE" : "PROJECT COMPLETE"
        (tag as NSString).draw(at: NSPoint(x: bubbleX + 16, y: bubbleY + 85), withAttributes: [.font: NSFont.systemFont(ofSize: 9, weight: .semibold), .foregroundColor: Puppy.green])
        let paragraph = NSMutableParagraphStyle(); paragraph.lineBreakMode = .byWordWrapping
        ("“\(title)” is done!" as NSString).draw(in: NSRect(x: bubbleX + 16, y: bubbleY + 15, width: bubbleWidth - 32, height: 61), withAttributes: [.font: NSFont.systemFont(ofSize: 17, weight: .semibold), .foregroundColor: NSColor(calibratedRed: 0.17, green: 0.28, blue: 0.22, alpha: 1), .paragraphStyle: paragraph])
        context.restoreGState()
    }
}

// A pair must be close in time and space; consume each pair to avoid triple-click repeats.
struct RightClickGesture {
    var lastTime: TimeInterval?
    var lastPoint = NSPoint.zero
    mutating func receive(time: TimeInterval, point: NSPoint, interval: TimeInterval) -> Bool {
        if let previous = lastTime, time >= previous, time - previous <= interval,
           hypot(point.x - lastPoint.x, point.y - lastPoint.y) <= 14 {
            lastTime = nil; return true
        }
        lastTime = time; lastPoint = point; return false
    }
    mutating func reset() { lastTime = nil }
}

final class DogDialogPanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }
}

// A single audio clock for each utterance avoids restarting a WAV player at
// chunk boundaries. Buffer before starting; completion belongs to one ticket.
final class ConversationAudio {
    private let engine = AVAudioEngine()
    private let player = AVAudioPlayerNode()
    private let pitch = AVAudioUnitTimePitch()
    private let format = AVAudioFormat(standardFormatWithSampleRate: 24000, channels: 1)!
    private var nextSequence = 0
    private var pending = 0
    private var buffered: Double = 0
    private var firstChunkAt: TimeInterval?
    private var firstChunkDuration: Double = 0
    private var started = false
    private var ended = false
    private var stopped = false
    var onStart: (() -> Void)?
    var onFinish: (() -> Void)?
    var speed: Float = 1 { didSet { pitch.rate = speed } }
    init() throws {
        engine.attach(player); engine.attach(pitch)
        engine.connect(player, to: pitch, format: format)
        engine.connect(pitch, to: engine.mainMixerNode, format: format)
        engine.prepare(); try engine.start()
    }
    func append(_ chunk: [String: Any]) throws {
        guard !stopped, !ended, let sequence = chunk["sequence"] as? Int,
              sequence == nextSequence else { throw NSError(domain:"MotchiAudio",code:1) }
        if chunk["final"] as? Bool == true {
            if chunk["failed"] as? Bool == true { stop(); onFinish?(); return }
            ended = true
        } else {
            guard chunk["sampleRate"] as? Int == 24000,
                  let encoded = chunk["pcm"] as? String, let data = Data(base64Encoded: encoded),
                  !data.isEmpty, data.count % 2 == 0, data.count <= 480000,
                  let buffer = AVAudioPCMBuffer(pcmFormat:format, frameCapacity:AVAudioFrameCount(data.count/2)),
                  let samples = buffer.floatChannelData?[0] else { throw NSError(domain:"MotchiAudio",code:2) }
            buffer.frameLength = AVAudioFrameCount(data.count/2)
            data.withUnsafeBytes { raw in
                for i in 0..<Int(buffer.frameLength) {
                    samples[i] = Float(Int16(littleEndian:raw.loadUnaligned(fromByteOffset:i*2,as:Int16.self)))/32768
                }
            }
            let seconds = Double(buffer.frameLength)/24000
            if firstChunkAt == nil { firstChunkAt = ProcessInfo.processInfo.systemUptime; firstChunkDuration = seconds }
            nextSequence += 1; pending += 1; buffered += seconds
            player.scheduleBuffer(buffer, completionCallbackType:.dataPlayedBack) { [weak self] _ in
                DispatchQueue.main.async {
                    guard let self = self, !self.stopped else { return }
                    self.pending -= 1
                    if self.ended && self.pending == 0 { self.complete() }
                }
            }
        }
        let elapsed = max(0.001, ProcessInfo.processInfo.systemUptime - (firstChunkAt ?? ProcessInfo.processInfo.systemUptime))
        let productionRate = (buffered - firstChunkDuration) / elapsed
        let safelyBuffered = buffered >= 5.12 * Double(max(1,speed)) && productionRate >= Double(speed) * 1.35
        // Slow synthesis waits for the complete utterance instead of audibly
        // starving between chunks. Fast synthesis starts on the buffered clock.
        if !started && (safelyBuffered || ended) && pending > 0 {
            started = true; player.play(); onStart?()
        }
        if ended && pending == 0 { complete() }
    }
    private func complete() { guard !stopped else { return }; stop(); onFinish?() }
    func stop() { stopped = true; player.stop(); engine.stop() }
}

final class Companion: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate, AVAudioPlayerDelegate {
    var projectURL: URL
    let initialProjectURL: URL
    var receiptURL: URL { projectURL.appendingPathComponent(".progress-pet-completion.json") }
    let preview = flag("--preview")
    let once = flag("--once")
    let duration = Double(option("--duration", fallback: "1.5")) ?? AnnouncementTiming.lifetime
    let emergence = 0.35
    var previousIDs: [String]?
    var timer: Timer?
    var animationTimer: Timer?
    var panel: NSPanel?
    var generation = 0
    var lastError: String?
    var statusItem: NSStatusItem?
    var reportPanel: DogDialogPanel?
    var dialogWeb: WKWebView?
    var dialogReady = false
    var entrance: [String: Any]?
    var catalog: [[String: Any]] = []
    var selectedID = ""
    var autoFollow = true
    var isEditing = false
    var conversationAnchor = ""
    var trackingQueue: [String] = []
    var seenTracking = Set(UserDefaults.standard.stringArray(forKey: "mochi.seenTracking") ?? [])
    var presentationToken = 0
    var trackingVisible = false
    var isDismissing = false
    var answerDelivery = AnswerDelivery()
    var noticePanel: NSPanel?
    var noticeWeb: WKWebView?
    var noticeReady = false
    var noticeQueue: [[String:Any]] = []
    var currentNotice: [String:Any]?
    var noticeTimer: Timer?
    var noticeDismissing = false
    var noticeGeneration = 0
    var latestSnapshot: [String: Any]?
    var attentionPresentation = AttentionPresentation()
    var seenManagedReplies = Set(UserDefaults.standard.stringArray(forKey:"mochi.seenManagedReplies") ?? [])
    var globalRightClickMonitor: Any?
    var localRightClickMonitor: Any?
    var globalDismissMonitor: Any?
    var localDismissMonitor: Any?
    var rightClickGesture = RightClickGesture()
    var shortcutItem: NSMenuItem?
    var shortcutEnabled = true
    let shortcutPreference = "dogHub.doubleRightClick"
    var bridge: Process?
    var bridgeInput: FileHandle?
    var bridgeOutput: FileHandle?
    var lastSnapshotTime: TimeInterval = 0
    var microphoneItem: NSMenuItem?
    var latestVoice: [String: Any]?
    var lastVoiceEvent: [String: Any]?
    var streamedVoice: ConversationAudio?
    var voicePlayer: AVAudioPlayer?
    var voiceTicket: [String: Any]?
    var microphoneEnabled = false
    let hudEnabled = flag("--hud")
    var hudExpanded = false
    var hudHeight: CGFloat = 440
    var hudAgentCount = 1
    var hudBarLength: CGFloat { CGFloat(104 + 24 * hudAgentCount) }
    var hudDock = UserDefaults.standard.string(forKey:"motchi.hud.dock") ?? "free"
    var hudHidden = UserDefaults.standard.bool(forKey: "motchi.hud.hidden")
    var hudDragMonitor: Any?
    var hudMenuItem: NSMenuItem?
    var hudHostAnchor: NSPoint?
    var hudHostDock = "free"
    var hudHostOwnsPet = false
    var hudHostLook: [String:Any] = [:]
    var hudCharacter = "motchi"
    var hudMotion = "system"
    var hudPetState = "idle"
    var hudPetEngaged = false
    var effectiveHudDock: String { hudHostAnchor == nil ? hudDock : hudHostDock }

    static func validHudLease(_ value: [String:Any], now: Double) -> Bool {
        guard value["protocol"] as? Int == 1, let expires=value["expires"] as? Double,
              expires.isFinite, expires > now, expires <= now+4,
              let x=value["x"] as? Double, let y=value["y"] as? Double,
              x.isFinite, y.isFinite, abs(x)<50000, abs(y)<50000 else { return false }
        return true
    }
    func refreshHudHost() {
        guard hudEnabled else { return }
        let lock=option("--lock"),now=Date().timeIntervalSince1970
        let old=hudHostAnchor,oldDock=hudHostDock,oldOwner=hudHostOwnsPet,oldLook=NSDictionary(dictionary:hudHostLook)
        hudHostAnchor=nil;hudHostOwnsPet=false;hudHostLook=[:]
        if let bytes=try? Data(contentsOf:URL(fileURLWithPath:lock+".hudhost.json")), bytes.count<2048,
           let data=(try? JSONSerialization.jsonObject(with:bytes)) as? [String:Any],Self.validHudLease(data,now:now),
           let x=data["x"] as? Double,let y=data["y"] as? Double {
            // Tauri reports top-left desktop points; AppKit uses bottom-left.
            let top=NSScreen.screens.first?.frame.maxY ?? 0
            hudHostAnchor=NSPoint(x:x-8,y:top-y+8)
            hudHostDock=data["edge"] as? String ?? "free"
            hudHostOwnsPet=data["characterOwner"] as? String == "hud"
            hudHostLook=data["look"] as? [String:Any] ?? [:]
        }
        if old != hudHostAnchor || oldDock != hudHostDock || oldOwner != hudHostOwnsPet || !oldLook.isEqual(to:hudHostLook) { updateHudWindow() }
        if hudHostAnchor != nil,let data=try? JSONSerialization.data(withJSONObject:["expanded":hudExpanded && !hudHidden,"at":now,"character":hudCharacter,"characterOwner":hudHostOwnsPet ? "hud" : "companion","petState":hudPetState,"engaged":hudPetEngaged,"motion":hudMotion,"microphone":microphoneEnabled]) {
            try? data.write(to:URL(fileURLWithPath:lock+".hudhost-state.json"),options:.atomic)
        }
    }

    static func clampedHudFrame(anchor: NSPoint, size: NSSize, screens: [NSRect]) -> NSRect {
        let areas = screens.isEmpty ? [NSRect(x: 0, y: 0, width: 1280, height: 800)] : screens
        let area = areas.first(where: { $0.insetBy(dx: -1, dy: -1).contains(anchor) }) ?? areas[0]
        let width = min(size.width, area.width), height = min(size.height, area.height)
        return NSRect(x: min(max(anchor.x, area.minX), area.maxX-width),
                      y: min(max(anchor.y-height, area.minY), area.maxY-height), width: width, height: height)
    }
    static func snappedHudBar(_ frame: NSRect, in area: NSRect, length: CGFloat = 128) -> (String, NSRect) {
        let threshold: CGFloat = 26
        let dock = frame.minX <= area.minX+threshold ? "left" : frame.maxX >= area.maxX-threshold ? "right" :
            frame.maxY >= area.maxY-threshold ? "top" : frame.minY <= area.minY+threshold ? "bottom" : "free"
        let size = ["left","right"].contains(dock) ? NSSize(width:64,height:length) : NSSize(width:length,height:64)
        var anchor=NSPoint(x:frame.minX,y:frame.maxY)
        if dock == "left" { anchor.x=area.minX }
        if dock == "right" { anchor.x=area.maxX-size.width }
        if dock == "top" { anchor.y=area.maxY }
        if dock == "bottom" { anchor.y=area.minY+size.height }
        return (dock, clampedHudFrame(anchor:anchor,size:size,screens:[area]))
    }
    func hudBarFrame() -> NSRect {
        let screens=NSScreen.screens.map { $0.visibleFrame.insetBy(dx:8,dy:8) }
        if let anchor=hudHostAnchor { return Self.clampedHudFrame(anchor:anchor,size:NSSize(width:64,height:64),screens:screens) }
        let first=screens.first ?? NSRect(x:0,y:0,width:1280,height:800),defaults=UserDefaults.standard
        var anchor=defaults.object(forKey:"motchi.hud.x") == nil ? NSPoint(x:first.midX-hudBarLength/2,y:first.maxY-12) :
            NSPoint(x:defaults.double(forKey:"motchi.hud.x"),y:defaults.double(forKey:"motchi.hud.y"))
        let area=screens.first(where:{$0.insetBy(dx:-1,dy:-1).contains(anchor)}) ?? first
        let size=["left","right"].contains(hudDock) ? NSSize(width:64,height:hudBarLength) : NSSize(width:hudBarLength,height:64)
        if hudDock == "left" { anchor.x=area.minX }
        if hudDock == "right" { anchor.x=area.maxX-size.width }
        if hudDock == "top" { anchor.y=area.maxY }
        if hudDock == "bottom" { anchor.y=area.minY+size.height }
        return Self.clampedHudFrame(anchor:anchor,size:size,screens:[area])
    }
    func hudFrame(expanded: Bool) -> NSRect {
        let bar=hudBarFrame()
        guard expanded else { return bar }
        return Self.expandedHudFrame(bar:bar,dock:effectiveHudDock,height:hudHeight,
                                     screens:NSScreen.screens.map{$0.visibleFrame.insetBy(dx:8,dy:8)}, panelWidth:hudHostLook["panelWidth"] as? Double)
    }
    static func expandedHudFrame(bar: NSRect, dock: String, height: CGFloat, screens: [NSRect], panelWidth: Double? = nil) -> NSRect {
        let area=screens.first(where:{$0.contains(NSPoint(x:bar.midX,y:bar.midY))}) ?? screens.first ?? NSRect(x:0,y:0,width:1280,height:800)
        let side=["left","right"].contains(dock)
        let below=bar.maxY-area.minY,above=area.maxY-bar.minY
        let opensAbove=dock == "bottom" || (dock == "free" && below < height && above > below)
        // Keep a floating horizontal bar outside its bubble even near a screen edge.
        let availableHeight=side ? area.height : (opensAbove ? above : below)
        let width=panelWidth.flatMap { $0.isFinite ? min(960,max(480,$0)) : nil } ?? (side ? 552 : 480)
        let size=NSSize(width:width,height:min(height,availableHeight))
        var anchor=NSPoint(x:bar.minX,y:bar.maxY)
        if dock == "right" { anchor.x=bar.maxX-size.width }
        if opensAbove { anchor.y=bar.minY+size.height }
        return Self.clampedHudFrame(anchor:anchor,size:size,screens:[area])
    }
    func makeHudWindow() {
        guard reportPanel == nil else { return }
        let frame = hudFrame(expanded: false)
        let window = DogDialogPanel(contentRect: frame, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        window.isOpaque=false; window.backgroundColor = .clear; window.hasShadow=false; window.level = .statusBar
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        if flag("--hub-managed") {
            // Match the HUD's Stage Manager placement and keep the composer above its canvas.
            window.isFloatingPanel = true
            window.level = NSWindow.Level(rawValue: NSWindow.Level.statusBar.rawValue + 2)
            window.collectionBehavior.insert(.stationary)
            if #available(macOS 13.0, *) { window.collectionBehavior.insert(.canJoinAllApplications) }
        }
        window.hidesOnDeactivate=false; window.isReleasedWhenClosed=false
        let config=WKWebViewConfiguration(); config.userContentController.add(self, name: "dog")
        config.userContentController.addUserScript(WKUserScript(source: "window.MOTCHI_HUD=true;window.MOTCHI_HOST_PET=\(hudHostOwnsPet)", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        let web=WKWebView(frame: NSRect(origin: .zero, size: frame.size), configuration: config)
        web.navigationDelegate=self; web.autoresizingMask=[.width,.height]; web.setValue(false, forKey: "drawsBackground"); web.underPageBackgroundColor = .clear
        window.contentView=web; reportPanel=window; dialogWeb=web
        let path=Bundle.main.path(forResource: "dialog", ofType: "html") ?? option("--dialog")
        if !path.isEmpty { let url=URL(fileURLWithPath:path);web.loadFileURL(url, allowingReadAccessTo:url.deletingLastPathComponent()) }
    }
    func updateHudWindow() {
        guard let window=reportPanel else { return }
        window.setFrame(hudFrame(expanded: hudExpanded), display: true)
        if hudHidden || ((hudHostAnchor != nil || flag("--hub-managed")) && !hudExpanded) { window.orderOut(nil) } else { window.alphaValue=1;window.orderFrontRegardless() }
        if dialogReady {
            let bar=hudBarFrame(),frame=window.frame
            let above=hudExpanded && !["left","right"].contains(effectiveHudDock) && abs(bar.minY-frame.minY)<1
            let data:[String:Any]=["expanded":hudExpanded,"look":hudHostLook,"dock":effectiveHudDock,"externalHost":hudHostAnchor != nil,"externalPet":hudHostOwnsPet,"above":above,"x":bar.minX-frame.minX,"y":frame.maxY-bar.maxY]
            if let encoded=try? JSONSerialization.data(withJSONObject:data),let json=String(data:encoded,encoding:.utf8) {
                dialogWeb?.evaluateJavaScript("window.placeHud(\(json))",completionHandler:nil)
            }
        }
        hudMenuItem?.title = hudHidden ? "Show Motchi island" : "Hide Motchi island"
    }
    func showHud(expanded: Bool) {
        makeHudWindow();hudHidden=false;hudExpanded=expanded
        UserDefaults.standard.set(false, forKey:"motchi.hud.hidden")
        updateHudWindow();refreshReport(force:true)
    }
    @objc func toggleHudVisibility() {
        dismissPresentedAttention()
        makeHudWindow();hudHidden.toggle();hudExpanded=false
        if hudHidden { requestBridge(["action":"desktopVoice", "dismissConversation":true]) }
        UserDefaults.standard.set(hudHidden, forKey:"motchi.hud.hidden");updateHudWindow()
    }
    func dragHud() {
        guard hudHostAnchor == nil else { return }
        guard hudDragMonitor == nil, let window=reportPanel else { return }
        let start=NSEvent.mouseLocation, origin=window.frame,barOrigin=hudBarFrame()
        hudDragMonitor=NSEvent.addLocalMonitorForEvents(matching:[.leftMouseDragged,.leftMouseUp]) { [weak self, weak window] event in
            guard let self=self, let window=window else { return event }
            let point=NSEvent.mouseLocation
            let frame=Self.clampedHudFrame(anchor:NSPoint(x:origin.minX+point.x-start.x,y:origin.maxY+point.y-start.y), size:origin.size,
                                          screens:NSScreen.screens.map { $0.visibleFrame.insetBy(dx:8,dy:8) })
            window.setFrame(frame,display:true)
            var bar=barOrigin.offsetBy(dx:frame.minX-origin.minX,dy:frame.minY-origin.minY)
            if event.type == .leftMouseUp {
                let areas=NSScreen.screens.map{$0.visibleFrame.insetBy(dx:8,dy:8)}
                if let area=areas.first(where:{$0.intersects(bar)}) ?? areas.first {
                    let snap=Self.snappedHudBar(bar,in:area,length:self.hudBarLength);self.hudDock=snap.0;bar=snap.1
                    UserDefaults.standard.set(self.hudDock,forKey:"motchi.hud.dock")
                }
            }
            UserDefaults.standard.set(bar.minX,forKey:"motchi.hud.x");UserDefaults.standard.set(bar.maxY,forKey:"motchi.hud.y")
            if event.type == .leftMouseUp {
                if let monitor=self.hudDragMonitor { NSEvent.removeMonitor(monitor) }
                self.hudDragMonitor=nil;self.updateHudWindow()
            }
            return event
        }
    }

    init(project: URL) {
        projectURL = project; initialProjectURL = project
        super.init()
    }
    // Receipt/project file access can wait for macOS consent or a file provider.
    // Keep it off the UI thread so chat, Stop and microphone controls stay alive.
    let completionQueue = DispatchQueue(label: "motchi.completion-files", qos: .utility)
    var completionCheckBusy = false
    func loadReceipt() { previousIDs = nil }
    func readProject() throws -> Project {
        let state = try JSONDecoder().decode(Project.self, from: Data(contentsOf: projectURL.appendingPathComponent(".progress-pet.json")))
        guard !state.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty, state.name.count <= 100,
              state.tasks.count <= 1000, Set(state.tasks.map(\.id)).count == state.tasks.count,
              state.tasks.allSatisfy({ !$0.id.isEmpty && !$0.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }) else {
            throw NSError(domain: "ProgressDog", code: 1, userInfo: [NSLocalizedDescriptionKey: "Invalid checklist"])
        }
        return state
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        if !flag("--hub-managed") { statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength) }
        statusItem?.button?.title = "🐶"; statusItem?.button?.toolTip = "Motchi · Project companion"
        let menu = NSMenu()
        let report = menu.addItem(withTitle: "Chat with Motchi / show projects", action: #selector(toggleReport), keyEquivalent: ""); report.target = self
        microphoneItem = menu.addItem(withTitle: "Enable microphone", action: #selector(toggleMicrophone), keyEquivalent: "")
        microphoneItem?.target = self
        if option("--edition", fallback: "combined") != "codex" {
            let android = menu.addItem(withTitle: "Connect Android calendar…", action: #selector(pairAndroid), keyEquivalent: ""); android.target = self
        }
        shortcutEnabled = UserDefaults.standard.object(forKey: shortcutPreference) as? Bool ?? true
        shortcutItem = menu.addItem(withTitle: "Double right-click for Motchi", action: #selector(toggleShortcut), keyEquivalent: "")
        shortcutItem?.target = self; shortcutItem?.state = shortcutEnabled ? .on : .off
        let item = menu.addItem(withTitle: "Preview completion celebration", action: #selector(showPreview), keyEquivalent: ""); item.target = self
        menu.addItem(.separator())
        let quit = menu.addItem(withTitle: "Quit Progress Dog", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"); quit.target = NSApp
        if hudEnabled {
            hudMenuItem=NSMenuItem(title:hudHidden ? "Show Motchi island" : "Hide Motchi island", action:#selector(toggleHudVisibility), keyEquivalent:"")
            hudMenuItem?.target=self;menu.insertItem(hudMenuItem!,at:1)
        }
        statusItem?.menu = menu
        if let owner = Int32(option("--hub-owner-pid")), owner > 1 {
            let lifetime = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in
                if kill(owner, 0) != 0 && errno == ESRCH { NSApp.terminate(nil) }
            }
            RunLoop.main.add(lifetime, forMode: .common)
        }
        output("Motchi 0.13.0 active: primary screen top-right; announcements \(duration)s total.")
        output("Progress Dog hub watching: \(initialProjectURL.path)")
        configureShortcut(); configureDismissal(); startBridge()
        if hudEnabled { refreshHudHost();makeHudWindow();updateHudWindow() }
        if preview { showPreview() }
        else {
            poll()
            if flag("--preview-on-start") && panel == nil { showPreview() }
            if flag("--report-on-start") { showReport() }
            timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.poll() }
            RunLoop.main.add(timer!, forMode: .common)
        }
    }
    @objc func toggleMicrophone() {
        requestBridge(["action":"desktopVoice", "enabled":!microphoneEnabled])
    }
    var dismissedVoiceTurns = Set<String>()
    func finishVoicePlayback() {
        streamedVoice?.stop(); streamedVoice = nil
        voicePlayer?.stop(); voicePlayer = nil
        if var ticket = voiceTicket {
            ticket["speaking"] = false; requestBridge(ticket)
        }
        voiceTicket = nil
    }
    func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) { if player === voicePlayer { finishVoicePlayback() } }
    func audioPlayerDecodeErrorDidOccur(_ player: AVAudioPlayer, error: Error?) { if player === voicePlayer { finishVoicePlayback() } }
    func receiveVoice(_ value: [String: Any]) {
        let state = value["state"] as? [String: Any] ?? [:]
        let speechOutput = state["speechOutput"] as? [String: Any] ?? [:]
        let speed = voicePlaybackSpeed(speechOutput["speed"])
        if let player = voicePlayer { configureVoiceSpeed(player, speed: speed) }
        streamedVoice?.speed = speed
        microphoneEnabled = state["enabled"] as? Bool ?? false
        microphoneItem?.title = microphoneEnabled ? "Pause microphone" : "Enable microphone"
        statusItem?.button?.toolTip = microphoneEnabled ? "Motchi · Microphone on · say Motchi / 莫奇" : "Motchi · Microphone paused"
        if !microphoneEnabled { finishVoicePlayback() }
        var visible = [[String: Any]]()
        for var event in value["events"] as? [[String: Any]] ?? [] {
            if event["dismissed"] as? Bool == true {
                finishVoicePlayback()
                answerDelivery.requests.removeAll(); dismissNotice(next:false)
                lastVoiceEvent = nil
                hideReport(endVoice:false)
                visible.append(event)
                continue
            }
            guard acceptsVoiceEvent(event, visible:conversationVisible, dismissed:dismissedVoiceTurns) else { continue }
            if event["stopPlayback"] as? Bool == true { finishVoicePlayback() }
            if presentsVoice(event, attention:hasPendingAttention, visible:conversationVisible) { showReport() }
            // Audio and late follow-ups cannot speak behind a dismissed bubble.
            guard conversationVisible else { continue }
            if event["helperPlayback"] as? Bool == true { continue }
            if let chunk = event["speechChunk"] as? [String: Any] {
                let operation = event["operationId"] as? String ?? ""
                if chunk["sequence"] as? Int == 0 && chunk["final"] as? Bool != true {
                    finishVoicePlayback()
                    let ticket: [String: Any] = ["action":"desktopVoice", "heartbeat":true,
                        "playbackTurnId":event["turnId"] ?? "", "playbackOperationId":operation]
                    voiceTicket = ticket
                    do {
                        let stream = try ConversationAudio(); streamedVoice = stream; stream.speed = speed
                        stream.onStart = { [weak self] in var start=ticket; start["speaking"]=true; self?.requestBridge(start) }
                        stream.onFinish = { [weak self] in
                            if self?.voiceTicket?["playbackOperationId"] as? String == operation { self?.finishVoicePlayback() }
                        }
                    } catch { finishVoicePlayback() }
                }
                if voiceTicket?["playbackOperationId"] as? String == operation {
                    do { try streamedVoice?.append(chunk) } catch { finishVoicePlayback() }
                }
            }
            if let encoded = event.removeValue(forKey: "wav") as? String, let data = Data(base64Encoded: encoded) {
                finishVoicePlayback()
                let ticket: [String: Any] = ["action":"desktopVoice", "heartbeat":true,
                    "playbackTurnId":event["turnId"] ?? "", "playbackOperationId":event["operationId"] ?? ""]
                voiceTicket = ticket
                do {
                    let player = try AVAudioPlayer(data: data); voicePlayer = player; player.delegate = self
                    configureVoiceSpeed(player, speed: speed)
                    if player.play() { var start = ticket; start["speaking"] = true; requestBridge(start) }
                    else { finishVoicePlayback() }
                } catch { finishVoicePlayback() }
            }
            if event["audioOnly"] as? Bool == true { continue }
            lastVoiceEvent = event; visible.append(event)
            if presentsVoice(event, attention: hasPendingAttention, visible: (hudEnabled ? hudExpanded && !hudHidden : reportPanel?.isVisible == true && !trackingVisible && !isDismissing)) {
                showReport()
            }
        }
        latestVoice = ["type":"desktopVoice", "state":state, "events":visible]
        if let requestID = value["requestId"] { latestVoice?["requestId"] = requestID }
        if let error = value["error"] { latestVoice?["error"] = error }
        if let latestVoice = latestVoice { sendToDialog(latestVoice) }
    }
    @objc func pairAndroid() { requestBridge(["action": "androidPairing"]) }
    func isCompatiblePython(_ path: String) -> Bool {
        guard !path.isEmpty, FileManager.default.isExecutableFile(atPath: path) else { return false }
        let check = Process(); check.executableURL = URL(fileURLWithPath: path)
        check.arguments = ["-c", "import sys, tomllib; assert sys.version_info >= (3, 11)"]
        check.standardInput = FileHandle.nullDevice; check.standardOutput = FileHandle.nullDevice; check.standardError = FileHandle.nullDevice
        do { try check.run(); check.waitUntilExit(); return check.terminationStatus == 0 } catch { return false }
    }
    func resolvePythonExecutable() -> String? {
        let configured = option("--python")
        if !configured.isEmpty, isCompatiblePython(configured) { return configured }
        let candidates = [
            "/opt/homebrew/bin/python3", "/opt/homebrew/bin/python3.13", "/opt/homebrew/bin/python3.12", "/opt/homebrew/bin/python3.11",
            "/usr/local/bin/python3", "/usr/local/bin/python3.13", "/usr/local/bin/python3.12", "/usr/local/bin/python3.11",
            "/Library/Frameworks/Python.framework/Versions/Current/bin/python3", "/usr/bin/python3"
        ]
        return candidates.first(where: isCompatiblePython)
    }
    func startBridge() {
        guard bridge?.isRunning != true else { return }
        let script = Bundle.main.path(forResource: "dog_bridge", ofType: "py") ?? option("--bridge")
        guard !script.isEmpty else { output("Project/chat bridge is missing."); return }
        guard let pythonPath = resolvePythonExecutable() else {
            let message = "Motchi service requires Python 3.11 or newer (with tomllib), but no compatible python3 runtime was found."
            output(message); sendToDialog(["type":"error", "error":message]); return
        }
        bridgeOutput?.readabilityHandler = nil
        let process = Process(); process.executableURL = URL(fileURLWithPath: pythonPath)
        if hudEnabled { var environment=ProcessInfo.processInfo.environment; environment["MOTCHI_HUD_DISCUSSION"]="1"; process.environment=environment }
        process.arguments = [script, "--project", initialProjectURL.path, "--edition", option("--edition", fallback: "combined")]
        let input = Pipe(), outputPipe = Pipe(); process.standardInput = input; process.standardOutput = outputPipe; process.standardError = FileHandle.nullDevice
        bridgeInput = input.fileHandleForWriting; bridgeOutput = outputPipe.fileHandleForReading
        let decoder = BridgeLineDecoder()
        let decoding = DispatchQueue(label: "motchi.bridge.decode")
        bridgeOutput?.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            decoding.async {
                let messages = decoder.append(data)
                DispatchQueue.main.async {
                    guard let self = self, self.bridge === process else { return }
                    if data.isEmpty {
                        self.bridgeOutput?.readabilityHandler = nil
                        self.sendToDialog(["type":"error", "error":"Project connection closed. Reopen Motchi to reconnect."])
                    } else { self.readBridge(messages) }
                }
            }
        }
        do { try process.run(); bridge = process; output("Local project and chat bridge started.") }
        catch { output("Cannot start project bridge: \(error.localizedDescription)") }
    }
    func openUnifiedSettings(_ section: String) {
            if hudHostAnchor != nil || NSRunningApplication.runningApplications(withBundleIdentifier: "io.motchi.hud").contains(where: { !$0.isTerminated }) {
                let request = option("--lock")+".hudsettings-open"
                let payload = try? JSONSerialization.data(withJSONObject: ["section":section])
                if FileManager.default.createFile(atPath: request, contents: payload) {
                    // The floating conversation must not cover the Settings
                    // window that belongs to the separate HUD process.
                    hideReport(animated:false)
                    NSRunningApplication.runningApplications(withBundleIdentifier: "io.motchi.hud").first?.activate(options: [.activateIgnoringOtherApps])
                    DispatchQueue.main.asyncAfter(deadline: .now()+2) { [weak self] in
                        guard let self = self, FileManager.default.fileExists(atPath: request) else { return }
                        try? FileManager.default.removeItem(atPath: request)
                        self.showDialog()
                        self.dialogWeb?.evaluateJavaScript("window.openLocalSettings?.('general')",completionHandler:nil)
                    }
                } else { dialogWeb?.evaluateJavaScript("window.openLocalSettings?.('general')",completionHandler:nil) }
            } else { dialogWeb?.evaluateJavaScript("window.openLocalSettings?.('general')",completionHandler:nil) }
    }
    func readBridge(_ messages: [[String: Any]]) {
        for var value in messages {
            if value["type"] as? String == "localUI" { openUnifiedSettings(value["section"] as? String ?? "hud-general"); continue }
            if value["type"] as? String == "androidPairing", let ticket = value["ticket"] as? String {
                let alert = NSAlert(); alert.messageText = "Connect Motchi on Android"
                alert.informativeText = "On the calendar, open Motchi and paste this pairing code. It expires in five minutes. Both devices must be on the same Wi-Fi.\n\nMac: \(value["address"] as? String ?? "")"
                let text = NSTextView(frame: NSRect(x: 0, y: 0, width: 480, height: 110))
                text.string = ticket; text.isEditable = false; text.isSelectable = true
                text.font = NSFont.monospacedSystemFont(ofSize: 11, weight: .regular)
                alert.accessoryView = text; alert.addButton(withTitle: "Copy pairing code"); alert.addButton(withTitle: "Close")
                NSApp.activate(ignoringOtherApps: true)
                if alert.runModal() == .alertFirstButtonReturn { NSPasteboard.general.clearContents(); NSPasteboard.general.setString(ticket, forType: .string) }
                continue
            }
            if value["type"] as? String == "desktopVoice" { receiveVoice(value); continue }
            if value["type"] as? String == "answer", value["action"] as? String == "settings", let preferences=value["settings"] as? [String:Any],let follow=preferences["followWorkingChat"] as? Bool { autoFollow=follow }
            if value["type"] as? String == "snapshot" {
                catalog = value["items"] as? [[String: Any]] ?? []
                if !catalog.contains(where: { $0["id"] as? String == selectedID }) {
                    let match = catalog.first(where: { $0["cwd"] as? String == initialProjectURL.path }) ?? catalog.first
                    selectedID = match?["id"] as? String ?? ""
                }
                let answering = (catalog.first(where: { $0["id"] as? String == selectedID })?["questions"] as? [[String: Any]] ?? []).contains(where: { $0["canReply"] as? Bool == true })
                let recommended = value["autoSelection"] as? String ?? ""
                let hasNewTask = catalog.contains { item in
                    guard let key = item["trackingKey"] as? String else { return false }
                    return !seenTracking.contains(key)
                }
                if hasNewTask { conversationAnchor = "" }
                if autoFollow && !isEditing && !answering && conversationAnchor.isEmpty && !recommended.isEmpty { selectedID = recommended }
                let presentation = attentionPresentation.next(value)
                let attention = presentation?.selection
                if let policy = value["notifications"] as? [String: Any] {
                    let inbox = value["attentionInbox"] as? [String:Any] ?? [:]
                    let rows = inbox["entries"] as? [[String:Any]] ?? []
                    let ready = Set(policy["entryIds"] as? [String] ?? [])
                    let passive = rows.filter { ready.contains($0["id"] as? String ?? "") && !["question","approval"].contains($0["kind"] as? String ?? "") }
                    for id in Set(passive.compactMap({ $0["selection"] as? String })) {
                        if let item=catalog.first(where:{$0["id"] as? String == id}), !needsUserResponse(item) { enqueueNotice(noticePayload(item,kind:"update")) }
                    }
                    let ids = (presentation?.ids ?? []) + passive.compactMap { $0["id"] as? String }
                    if !ids.isEmpty {
                        requestBridge(["action":"attentionAction", "operation":"noticeShown", "entryIds":ids,
                                    "operationId":UUID().uuidString, "requestId":"notice-" + UUID().uuidString])
                    }
                }
                for item in catalog {
                    if let key = item["managedReplyKey"] as? String, !seenManagedReplies.contains(key) {
                        seenManagedReplies.insert(key)
                        if item["doneNotices"] as? Bool != false { enqueueNotice(noticePayload(item,kind:"complete")) }
                    }
                }
                for notice in value["hudNotices"] as? [[String:Any]] ?? [] {
                    guard let id=notice["id"] as? String else { continue }
                    let key="hud-notice:"+id
                    if !seenManagedReplies.contains(key) {
                        seenManagedReplies.insert(key)
                        if presentsHudNotice(notice, now:Date().timeIntervalSince1970) {
                            enqueueNotice(notice.merging(["global":true]) { _,new in new })
                        }
                    }
                }
                UserDefaults.standard.set(Array(seenManagedReplies.suffix(1000)),forKey:"mochi.seenManagedReplies")
                // New requests must surface even while a draft or another question exists.
                // The page keeps each project's draft and in-flight reply separately.
                if let attention = attention { selectedID = attention }
                adoptSelection(); value["selection"] = selectedID; value["autoFollow"] = autoFollow
                if let attention = attention { value["attentionSelection"] = attention }
                latestSnapshot = value
                sendToDialog(value)
                if attention != nil {
                    output("Codex question or approval attention popup for a connected project.")
                    showDialog()
                }
                for item in catalog where item["status"] as? String == "active" {
                    if let key = item["trackingKey"] as? String, !seenTracking.contains(key), let id = item["id"] as? String {
                        seenTracking.insert(key); if item["monitorNotices"] as? Bool != false { trackingQueue.append(id) }
                    }
                }
                UserDefaults.standard.set(Array(seenTracking.suffix(1000)), forKey: "mochi.seenTracking")
                showNextTracking()
                checkAllCompletions()
            } else {
                sendToDialog(value)
                if value["type"] as? String == "answer", let id = value["requestId"] as? String,
                   answerDelivery.finish(id: id, selection: value["selection"] as? String ?? "") {
                    let selection = value["selection"] as? String ?? ""
                    let target = value["routedSelection"] as? String ?? selection
                    if var item=catalog.first(where:{$0["id"] as? String == target}) {
                        item["agentSource"]="motchi";item["agentName"]="Motchi"
                        enqueueNotice(noticePayload(item,kind:"reply",text:value["text"] as? String ?? value["error"] as? String))
                    }
                }
            }
        }
    }
    let bridgeWriter = DispatchQueue(label: "motchi.bridge.write")
    func requestBridge(_ value: [String: Any]) {
        guard let bridge = bridge, bridge.isRunning,
              var data = try? JSONSerialization.data(withJSONObject: value) else { return }
        data.append(10)
        let input = bridgeInput, payload = data
        // A busy project lookup must never block Close, drawing or playback.
        bridgeWriter.async {
            guard bridge.isRunning else { return }
            do { try input?.write(contentsOf: payload) }
            catch { DispatchQueue.main.async { output("Project bridge disconnected.") } }
        }
    }
    func sendToDialog(_ value: [String: Any]) {
        guard dialogReady, let data = try? JSONSerialization.data(withJSONObject: value), let json = String(data: data, encoding: .utf8) else { return }
        dialogWeb?.evaluateJavaScript("window.receive(\(json))", completionHandler: nil)
    }
    func adoptSelection() {
        if let cwd = catalog.first(where: { $0["id"] as? String == selectedID })?["cwd"] as? String, cwd != projectURL.path {
            projectURL = URL(fileURLWithPath: cwd, isDirectory: true); loadReceipt()
        }
    }
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let value = message.body as? [String: Any] else { return }
        if message.webView === noticeWeb {
            if value["action"] as? String == "noticeReady" { noticeReady=true;renderNotice();return }
            guard let notice=currentNotice, value["id"] as? String == notice["id"] as? String else { return }
            switch value["action"] as? String {
            case "noticeDismiss": dismissNotice()
            case "noticeHover": if value["hover"] as? Bool == true { noticeTimer?.invalidate() } else { scheduleNoticeDismissal() }
            case "noticeOpen":
                if notice["global"] as? Bool == true {
                    showDialog();sendToDialog(["type":"showNotices"]);break
                }
                let target=notice["selection"] as? String ?? ""
                guard catalog.contains(where:{$0["id"] as? String == target}) else { dismissNotice();return }
                selectedID=target;adoptSelection();showDialog()
                sendToDialog(["type":"showAnswer","selection":target])
            default:break
            }
            return
        }
        switch value["action"] as? String {
        case "ready":
            dialogReady = true
            if let latestSnapshot = latestSnapshot { sendToDialog(latestSnapshot) }
            if var voice = latestVoice {
                voice["events"] = lastVoiceEvent.map { [$0] } ?? []
                sendToDialog(voice)
            }
            if hudEnabled { updateHudWindow() } else { presentEntrance() }
            refreshReport(force: true)
        case "openUnifiedSettings": openUnifiedSettings(value["section"] as? String ?? "general")
        case "desktopVoice", "settings", "attentionAction", "phoneStatus": requestBridge(value)
        case "hudReady": if hudEnabled { updateHudWindow() }
        case "hudCharacter":
            if let state=value["petState"] as? String,["idle","question","listening","thinking","speaking","complete"].contains(state) { hudPetState=state }
            if let engaged=value["engaged"] as? Bool { hudPetEngaged=engaged }
            if let motion=value["motion"] as? String,["system","full","reduced"].contains(motion) { hudMotion=motion }
            if let character=value["character"] as? String,["motchi","shiba","husky","cat"].contains(character) { hudCharacter=character }
            refreshHudHost()
        case "hudMetrics":
            if hudEnabled, let count=value["count"] as? Int, (1...3).contains(count), count != hudAgentCount { hudAgentCount=count;updateHudWindow() }
        case "hudSize":
            if hudEnabled, let height=value["height"] as? Double, height.isFinite {
                let safe=CGFloat(min(620,max(350,height)))
                if abs(hudHeight-safe)>1 { hudHeight=safe;if hudExpanded { updateHudWindow() } }
            }
        case "hudExpand":
            if hudEnabled {
                showHud(expanded:true)
                if microphoneEnabled && value["listen"] as? Bool != false { requestBridge(["action":"desktopVoice", "enabled":true, "activate":true]) }
            }
        case "hudReset":
            if hudEnabled {
                hudDock="free";UserDefaults.standard.removeObject(forKey:"motchi.hud.dock")
                UserDefaults.standard.removeObject(forKey:"motchi.hud.x");UserDefaults.standard.removeObject(forKey:"motchi.hud.y")
                updateHudWindow()
            }
        case "hudHide": if hudEnabled && !hudHidden { toggleHudVisibility() }
        case "hudDrag": if hudEnabled { dragHud() }
        case "dismiss":
            hideReport()
        case "select":
            if let selected = value["selection"] as? String, catalog.contains(where: { $0["id"] as? String == selected }) {
                selectedID = selected; autoFollow = value["autoFollow"] as? Bool ?? false; adoptSelection()
                if value["keepConversation"] as? Bool == true, let recommended = latestSnapshot?["autoSelection"] as? String {
                    conversationAnchor = catalog.first(where: { $0["id"] as? String == recommended })?["trackingKey"] as? String ?? recommended
                } else { conversationAnchor = "" }
            }
        case "follow": autoFollow = value["autoFollow"] as? Bool ?? true; conversationAnchor = ""; refreshReport(force: true)
        case "editing": isEditing = value["editing"] as? Bool ?? false
        case "stopChat", "chatHistory", "clearChatHistory", "compactChat": requestBridge(value)
        case "projectPlanning", "preferenceSuggestion", "workImpact", "projectMemory", "setTaskLifecycle", "ask", "replyQuestion", "askApproval", "decideApproval", "sendAgentMessage", "startTask", "sendTurn", "stopTask", "addWork", "addChecklist", "setChecklistDone", "undoChecklistChange", "retryWork", "agentConfirmWork", "agentDiscardWork", "agentProposeWork":
            if acceptsConversationRequest(value, catalog:catalog) {
                if ["ask", "askApproval"].contains(value["action"] as? String ?? ""), let id = value["requestId"] as? String {
                    answerDelivery.begin(id: id, selection: value["selection"] as? String ?? "")
                }
                requestBridge(value)
            } else {
                var failure = value
                failure["type"] = "answer"
                failure["error"] = "This chat is not available yet. Wait for it to reconnect or ask Motchi in open conversation. Nothing was sent."
                failure["deliveryStatus"] = "failed"
                sendToDialog(failure)
            }
        case "refresh": requestBridge(["action": "refresh"])
        case "openThread":
            if let tid = value["threadId"] as? String, UUID(uuidString: tid) != nil,
               catalog.contains(where: { $0["threadId"] as? String == tid }), let url = URL(string: "codex://threads/\(tid)") {
                NSWorkspace.shared.open(url)
            }
        default: break
        }
    }
    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let scheme = navigationAction.request.url?.scheme
        let name = navigationAction.request.url?.lastPathComponent ?? ""
        let isCompanionPage = ["dialog.html", "notice.html"].contains(name) && navigationAction.navigationType == .other
        decisionHandler((scheme == "about" || (scheme == "file" && isCompanionPage)) ? .allow : .cancel)
    }
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        if let win = webView.window {
            panel.beginSheetModal(for: win) { response in
                completionHandler(response == .OK ? panel.urls : nil)
            }
        } else {
            completionHandler(panel.runModal() == .OK ? panel.urls : nil)
        }
    }
    func configureShortcut() {
        if let monitor = globalRightClickMonitor { NSEvent.removeMonitor(monitor) }
        if let monitor = localRightClickMonitor { NSEvent.removeMonitor(monitor) }
        globalRightClickMonitor = nil; localRightClickMonitor = nil; rightClickGesture.reset()
        guard shortcutEnabled else { return }
        globalRightClickMonitor = NSEvent.addGlobalMonitorForEvents(matching: .rightMouseUp) { [weak self] event in self?.receiveRightClick(event) }
        localRightClickMonitor = NSEvent.addLocalMonitorForEvents(matching: .rightMouseUp) { [weak self] event in self?.receiveRightClick(event); return event }
        output(globalRightClickMonitor == nil ? "Cursor shortcut unavailable; use the dog menu." : "Double right-click shortcut enabled.")
    }
    func configureDismissal() {
        let mask: NSEvent.EventTypeMask = [.leftMouseDown, .rightMouseDown, .otherMouseDown]
        globalDismissMonitor = NSEvent.addGlobalMonitorForEvents(matching: mask) { [weak self] _ in self?.hideReport() }
        localDismissMonitor = NSEvent.addLocalMonitorForEvents(matching: mask) { [weak self] event in
            if event.window !== self?.reportPanel { self?.hideReport() }; return event
        }
    }
    func receiveRightClick(_ event: NSEvent) {
        if rightClickGesture.receive(time: event.timestamp, point: NSEvent.mouseLocation, interval: NSEvent.doubleClickInterval) { showReport() }
    }
    @objc func toggleReport() { if (hudEnabled ? hudExpanded && !hudHidden : reportPanel?.isVisible == true && !isDismissing) { hideReport() } else { showReport() } }
    @objc func toggleShortcut() {
        shortcutEnabled.toggle(); shortcutItem?.state = shortcutEnabled ? .on : .off
        UserDefaults.standard.set(shortcutEnabled, forKey: shortcutPreference); configureShortcut()
    }
    func dismissPresentedAttention() {
        guard conversationVisible, let snapshot = latestSnapshot else { return }
        let ids = attentionPresentation.dismiss(snapshot, selection:selectedID)
        guard !ids.isEmpty else { return }
        requestBridge(["action":"attentionAction", "operation":"dismiss", "entryIds":ids,
                       "operationId":UUID().uuidString, "requestId":"dismiss-" + UUID().uuidString])
    }
    func endVisibleVoice() {
        if let state = latestVoice?["state"] as? [String:Any], let turn = state["turnId"] as? String {
            if dismissedVoiceTurns.count > 64 { dismissedVoiceTurns.removeAll() }
            dismissedVoiceTurns.insert(turn)
        }
        finishVoicePlayback()
        requestBridge(["action":"desktopVoice", "dismissConversation":true])
    }
    func hideReport(animated: Bool = true, endVoice: Bool = true) {
        if endVoice && conversationVisible { endVisibleVoice() }
        dismissPresentedAttention()
        if hudEnabled { hudExpanded=false;answerDelivery.dismiss();updateHudWindow();return }
        guard !isDismissing || !animated else { return }
        answerDelivery.dismiss()
        presentationToken += 1; trackingVisible = false
        guard let window = reportPanel, window.isVisible else { return }
        guard animated, dialogReady, !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion else {
            isDismissing = false; window.orderOut(nil); return
        }
        isDismissing = true
        let token = presentationToken
        // Outside clicks, Escape, close and the menu share the same return leap.
        dialogWeb?.evaluateJavaScript("window.departMochi()", completionHandler: nil)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.78) { [weak self] in
            guard let self = self, self.presentationToken == token, self.isDismissing else { return }
            self.isDismissing = false; self.reportPanel?.orderOut(nil)
            self.outputDismissal()
        }
    }
    func outputDismissal() { output("Motchi dismissal finished: return leap, then close.") }
    var conversationVisible: Bool { hudEnabled ? hudExpanded && !hudHidden : reportPanel?.isVisible == true && !trackingVisible && !isDismissing }
    func enqueueNotice(_ notice:[String:Any]) {
        guard !conversationVisible, !hasPendingAttention, !hudHidden else { return }
        noticeQueue.append(notice);noticeQueue=Array(noticeQueue.suffix(5));showNextNotice()
    }
    func showNextNotice() {
        guard currentNotice == nil, !noticeDismissing, !noticeQueue.isEmpty, !conversationVisible, !hasPendingAttention, !hudHidden else { return }
        currentNotice=noticeQueue.removeFirst()
        if noticePanel == nil {
            let window=NSPanel(contentRect:NSRect(x:0,y:0,width:350,height:160),styleMask:[.borderless,.nonactivatingPanel],backing:.buffered,defer:false)
            window.isOpaque=false;window.backgroundColor = .clear;window.hasShadow=false;window.level = .statusBar
            window.collectionBehavior=[.canJoinAllSpaces,.fullScreenAuxiliary,.ignoresCycle];window.hidesOnDeactivate=false;window.isReleasedWhenClosed=false
            let config=WKWebViewConfiguration();config.userContentController.add(self,name:"dog")
            let web=WKWebView(frame:NSRect(x:0,y:0,width:350,height:160),configuration:config)
            web.navigationDelegate=self;web.autoresizingMask=[.width,.height];web.setValue(false,forKey:"drawsBackground");web.underPageBackgroundColor = .clear
            window.contentView=web;noticePanel=window;noticeWeb=web
            let path=Bundle.main.path(forResource:"notice",ofType:"html") ?? URL(fileURLWithPath:option("--dialog")).deletingLastPathComponent().appendingPathComponent("notice.html").path
            let url=URL(fileURLWithPath:path);web.loadFileURL(url,allowingReadAccessTo:url.deletingLastPathComponent())
        }
        let bar=hudBarFrame(),screens=NSScreen.screens.map{$0.visibleFrame.insetBy(dx:8,dy:8)}
        let area=screens.first(where:{$0.contains(NSPoint(x:bar.midX,y:bar.midY))}) ?? screens.first ?? NSRect(x:0,y:0,width:1280,height:800)
        var anchor=NSPoint(x:area.maxX-350,y:area.maxY)
        if hudEnabled {
            switch effectiveHudDock {
            case "left":anchor=NSPoint(x:bar.maxX+2,y:bar.maxY)
            case "right":anchor=NSPoint(x:bar.minX-352,y:bar.maxY)
            case "bottom":anchor=NSPoint(x:bar.midX-175,y:bar.maxY+162)
            default:anchor=NSPoint(x:bar.midX-175,y:bar.minY-2)
            }
        }
        noticePanel?.setFrame(Self.clampedHudFrame(anchor:anchor,size:NSSize(width:350,height:160),screens:[area]),display:true)
        renderNotice()
    }
    func renderNotice() {
        guard noticeReady,let notice=currentNotice,let data=try? JSONSerialization.data(withJSONObject:notice),let json=String(data:data,encoding:.utf8) else{return}
        noticeWeb?.evaluateJavaScript("window.showNotice(\(json))") { [weak self] _,error in
            guard let self=self,error == nil,self.currentNotice?["id"] as? String == notice["id"] as? String else{return}
            self.noticePanel?.orderFrontRegardless();self.scheduleNoticeDismissal()
        }
    }
    func scheduleNoticeDismissal() { noticeTimer?.invalidate();noticeTimer=Timer.scheduledTimer(withTimeInterval:8,repeats:false) { [weak self] _ in self?.dismissNotice() } }
    func dismissNotice(next:Bool=true) {
        noticeTimer?.invalidate();noticeGeneration += 1
        let token=noticeGeneration
        currentNotice=nil
        if !next { noticeDismissing=false;noticePanel?.orderOut(nil);noticeQueue.removeAll();return }
        noticeDismissing=true;noticeWeb?.evaluateJavaScript("window.hideNotice()",completionHandler:nil)
        DispatchQueue.main.asyncAfter(deadline:.now()+0.18) { [weak self] in
            guard let self=self,self.noticeGeneration==token else{return}
            self.noticeDismissing=false;self.noticePanel?.orderOut(nil);self.showNextNotice()
        }
    }
    func showNextTracking() {
        let queued=trackingQueue;trackingQueue.removeAll()
        for id in queued {
            if let item=catalog.first(where:{$0["id"] as? String == id}),item["status"] as? String == "active" { enqueueNotice(noticePayload(item,kind:"monitor")) }
        }
    }
    func scheduleTrackingDismissal(token: Int) {
        let reduced = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        DispatchQueue.main.asyncAfter(deadline: .now() + (reduced ? duration : AnnouncementTiming.fadeStart(lifetime: duration))) { [weak self] in
            guard let self = self, self.presentationToken == token, self.trackingVisible else { return }
            if reduced { self.hideReport(animated: false); self.showNextTracking(); return }
            self.dialogWeb?.evaluateJavaScript("window.departMochi()", completionHandler: nil)
            DispatchQueue.main.asyncAfter(deadline: .now() + AnnouncementTiming.fade) { [weak self] in
                guard let self = self, self.presentationToken == token, self.trackingVisible else { return }
                self.hideReport(animated: false)
                self.showNextTracking()
            }
        }
    }
    func checkAllCompletions() {
        guard !completionCheckBusy else { return }
        completionCheckBusy = true
        let folders = Array(Set(catalog.compactMap { $0["cwd"] as? String } + [initialProjectURL.path]))
        completionQueue.async { [weak self] in
            var candidates: [(String, String, [String])] = []
            for cwd in folders {
                let base = URL(fileURLWithPath: cwd, isDirectory: true)
                guard let data = try? Data(contentsOf: base.appendingPathComponent(".progress-pet.json")),
                      let state = try? JSONDecoder().decode(Project.self, from: data), !state.tasks.isEmpty,
                      !state.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty, state.name.count <= 100,
                      state.tasks.count <= 1000, Set(state.tasks.map(\.id)).count == state.tasks.count,
                      state.tasks.allSatisfy({ !$0.id.isEmpty && !$0.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }) else { continue }
                let receipt = base.appendingPathComponent(".progress-pet-completion.json")
                let saved = (try? Data(contentsOf: receipt)).flatMap { try? JSONDecoder().decode(Receipt.self, from: $0) }
                let ids = state.tasks.map(\.id).sorted()
                if state.tasks.allSatisfy(\.done) {
                    if ids != saved?.taskIDs { candidates.append((cwd, state.name, ids)) }
                } else if saved?.taskIDs != nil {
                    try? JSONEncoder().encode(Receipt(taskIDs: nil)).write(to: receipt, options: .atomic)
                }
            }
            DispatchQueue.main.async { [weak self] in
                guard let self = self else { return }
                self.completionCheckBusy = false
                guard self.canCelebrate, let (cwd, name, ids) = candidates.first(where: { candidate in
                    guard let row = self.catalog.first(where: { $0["cwd"] as? String == candidate.0 }), row["doneNotices"] as? Bool != false,
                          let overall = row["overallProgress"] as? [String: Any],
                          let tasks = overall["tasks"] as? [[String: Any]], !tasks.isEmpty else { return false }
                    return tasks.allSatisfy { $0["done"] as? Bool == true } && tasks.compactMap { $0["id"] as? String }.sorted() == candidate.2
                }) else { return }
                self.completionQueue.async {
                    let receipt = URL(fileURLWithPath: cwd, isDirectory: true).appendingPathComponent(".progress-pet-completion.json")
                    try? JSONEncoder().encode(Receipt(taskIDs: ids)).write(to: receipt, options: .atomic)
                }
                if var item=self.catalog.first(where:{$0["cwd"] as? String == cwd}) {
                    item["title"]=name
                    item["agentSource"]="motchi";item["agentName"]="Motchi"
                    self.enqueueNotice(noticePayload(item,kind:"checklist",text:"All recorded checklist tasks are checked. Review the result when you’re ready."))
                }
            }
        }
    }
    var hasPendingAttention: Bool {
        catalog.contains { !(($0["questions"] as? [[String: Any]] ?? []) + ($0["approvals"] as? [[String: Any]] ?? [])).isEmpty }
    }
    var canCelebrate: Bool { !hasPendingAttention && !conversationVisible && panel?.isVisible != true }
    func presentEntrance() {
        guard dialogReady, let entrance = entrance,
              let data = try? JSONSerialization.data(withJSONObject: entrance),
              let json = String(data: data, encoding: .utf8) else { return }
        let token = presentationToken
        dialogWeb?.evaluateJavaScript("window.presentMochi(\(json))") { [weak self] _, error in
            guard let self = self, self.presentationToken == token, !self.isDismissing, error == nil else { return }
            self.reportPanel?.alphaValue = 1
            if self.trackingVisible { self.scheduleTrackingDismissal(token: token) }
        }
    }
    @objc func showReport() {
        showDialog()
    }
    func showDialog(trackingTitle: String? = nil, celebration: Bool = false, previewCelebration: Bool = false) {
        dismissNotice(next:false)
        if hudEnabled { showHud(expanded:true);return }
        // A second wake/attention/snapshot can update this conversation in
        // place. Only a genuinely hidden popup gets an entrance animation.
        if trackingTitle == nil && reportPanel?.isVisible == true && !trackingVisible && !isDismissing {
            refreshReport(force: true)
            return
        }
        presentationToken += 1; trackingVisible = trackingTitle != nil; isDismissing = false
        startBridge()
        guard let screen = NSScreen.screens.first ?? NSScreen.main else { return }
        let area = screen.visibleFrame.insetBy(dx: 7, dy: 7)
        let frame: NSRect
        if trackingTitle != nil { frame = trackingFrame(in: area) }
        else {
            let size = NSSize(width: min(570, area.width), height: min(590, area.height))
            frame = NSRect(x: area.maxX - size.width, y: area.maxY - size.height, width: size.width, height: size.height)
        }
        let size = frame.size, x = frame.minX, y = frame.minY
        entrance = ["x": 65, "y": 158,
                    "mode": trackingTitle == nil ? "chat" : "tracking",
                    "placement": "topRight",
                    "projectTitle": trackingTitle ?? "", "celebration": celebration, "previewCelebration": previewCelebration,
                    "reduceMotion": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion]
        if reportPanel == nil {
            let window = DogDialogPanel(contentRect: NSRect(origin: NSPoint(x: x, y: y), size: size), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
            window.isOpaque = false; window.backgroundColor = .clear; window.hasShadow = false; window.level = .statusBar
            window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle, .stationary]
            window.ignoresMouseEvents = false; window.hidesOnDeactivate = false; window.isReleasedWhenClosed = false
            let config = WKWebViewConfiguration(); config.userContentController.add(self, name: "dog")
            let web = WKWebView(frame: NSRect(origin: .zero, size: size), configuration: config)
            web.navigationDelegate = self; web.uiDelegate = self; web.autoresizingMask = [.width, .height]; web.setValue(false, forKey: "drawsBackground")
            web.underPageBackgroundColor = .clear
            window.contentView = web; reportPanel = window; dialogWeb = web
            let path = Bundle.main.path(forResource: "dialog", ofType: "html") ?? option("--dialog")
            if !path.isEmpty { let url = URL(fileURLWithPath: path); web.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent()) }
        }
        guard let window = reportPanel else { return }
        if trackingTitle == nil { generation += 1; animationTimer?.invalidate(); panel?.orderOut(nil) }
        window.ignoresMouseEvents = trackingTitle != nil
        window.alphaValue = 0
        window.setFrame(NSRect(origin: NSPoint(x: x, y: y), size: size), display: false)
        presentEntrance()
        window.orderFrontRegardless(); refreshReport(force: true)
        output("Motchi 0.13.0 opened at primary screen top right: \(trackingTitle != nil ? "1.5-second tracking announcement" : "Codex dialog").")
    }
    func refreshReport(force: Bool = false) {
        let now = ProcessInfo.processInfo.systemUptime
        if force || now - lastSnapshotTime >= 2 { lastSnapshotTime = now; requestBridge(["action": "snapshot"]) }
    }
    func applicationWillTerminate(_ notification: Notification) {
        for monitor in [globalRightClickMonitor, localRightClickMonitor, globalDismissMonitor, localDismissMonitor] { if let monitor = monitor { NSEvent.removeMonitor(monitor) } }
        finishVoicePlayback()
        bridgeOutput?.readabilityHandler = nil; try? bridgeInput?.close()
        let end = Date().addingTimeInterval(2)
        while bridge?.isRunning == true && Date() < end { Thread.sleep(forTimeInterval: 0.05) }
        if bridge?.isRunning == true { bridge?.terminate() }
    }
    @objc func showPreview() { show(name: catalog.first(where: { $0["cwd"] as? String == projectURL.path })?["title"] as? String ?? projectURL.lastPathComponent, isPreview: true) }
    func saveReceipt(_ ids: [String]?) {
        do { try JSONEncoder().encode(Receipt(taskIDs: ids)).write(to: receiptURL, options: .atomic) }
        catch { output("Could not persist completion receipt: \(error.localizedDescription)") }
    }
    func poll() {
        refreshHudHost()
        startBridge()
        refreshReport()
        let lock = option("--lock")
        if FileManager.default.fileExists(atPath: lock + ".stop") {
            try? FileManager.default.removeItem(atPath: lock + ".stop")
            output("Progress Dog stopped."); NSApp.terminate(nil); return
        }
        if FileManager.default.fileExists(atPath: lock + ".report") {
            try? FileManager.default.removeItem(atPath: lock + ".report"); showReport()
        }
        if FileManager.default.fileExists(atPath: lock + ".talk") {
            try? FileManager.default.removeItem(atPath: lock + ".talk"); showReport()
            if flag("--hub-managed"), let window = reportPanel {
                NSApp.unhideWithoutActivation()
                window.makeKeyAndOrderFront(nil)
            }
            sendToDialog(["type":"petInteraction"])
            if microphoneEnabled { requestBridge(["action":"desktopVoice","enabled":true,"activate":true]) }
        }
        checkAllCompletions()
    }

    func show(name: String, isPreview: Bool) {
        // The shared web artwork keeps the chosen character for completion too.
        showDialog(trackingTitle: name, celebration: true, previewCelebration: isPreview)
        output("\(isPreview ? "Preview" : "Celebration"): \(name) is done!")
        if preview || (once && !isPreview) {
            DispatchQueue.main.asyncAfter(deadline: .now() + duration + 0.5) { NSApp.terminate(nil) }
        }
    }

}

if flag("--audio-stream-self-test") {
    do {
        let stream = try ConversationAudio(); var starts=0; var finishes=0
        stream.onStart={starts += 1}; stream.onFinish={finishes += 1}
        let chunk: [String:Any] = ["sequence":0,"sampleRate":24000,"pcm":Data(repeating:0,count:9600).base64EncodedString()]
        try stream.append(chunk)
        assert(starts==0, "Short incomplete stream must stay buffered")
        try stream.append(["sequence":1,"final":true])
        let until=Date().addingTimeInterval(3)
        while finishes==0 && Date()<until { RunLoop.current.run(until:Date().addingTimeInterval(0.02)) }
        assert(starts==1 && finishes==1, "One continuous playback start and completion")
        stream.stop(); assert(finishes==1)
        do { try stream.append(chunk); fatalError("Cancelled stream accepted audio") } catch {}
        output("PASS: buffered PCM, one playback ticket, completion and cancellation (silent audio)");exit(0)
    } catch { output("Audio stream test failed: \(error)"); exit(1) }
}

if flag("--self-test") {
    var gesture = RightClickGesture()
    func check(_ condition: Bool, _ label: String) { if !condition { fatalError(label) } }
    check(Companion.validHudLease(["protocol":1,"expires":103.0,"x":-1440.0,"y":200.0],now:100),"a fresh HUD lease supports negative display origins")
    check(!Companion.validHudLease(["protocol":1,"expires":99.0,"x":1.0,"y":2.0],now:100),"expired host restores native island")
    check(!Companion.validHudLease(["protocol":1,"expires":110.0,"x":1.0,"y":2.0],now:100),"invalid future lease cannot hide island indefinitely")
    check(!Companion.validHudLease(["protocol":1,"expires":103.0,"x":Double.nan,"y":2.0],now:100),"invalid anchor cannot move native window")
    let decoder = BridgeLineDecoder()
    var decoded = [[String: Any]]()
    for byte in Data("{\"text\":\"莫奇\"}\ninvalid\n{\"ready\":true}\n".utf8) { decoded += decoder.append(Data([byte])) }
    check(decoded.count == 2 && decoded[0]["text"] as? String == "莫奇" && decoded[1]["ready"] as? Bool == true, "fragmented UTF-8 and invalid lines preserve event order")
    let large = Data(("{\"text\":\"" + String(repeating:"x", count:2_000_000) + "\"}\n{\"type\":\"desktopVoice\"}\n").utf8)
    let decodeStart = Date(); decoded = []
    for start in stride(from:0, to:large.count, by:640) { decoded += decoder.append(large[start..<min(start+640,large.count)]) }
    check(decoded.count == 2 && decoded[1]["type"] as? String == "desktopVoice", "wake events survive large fragmented project snapshots")
    output("2 MB fragmented snapshot decoded in \(Int(Date().timeIntervalSince(decodeStart)*1000)) ms")
    let p = NSPoint(x: 100, y: 100)
    check(!gesture.receive(time: 1, point: p, interval: 0.5), "single click")
    check(!acceptsVoiceEvent(["turnId":"old","audioOnly":true], visible:false, dismissed:[]), "hidden audio stays silent")
    check(!acceptsVoiceEvent(["turnId":"old","ready":true], visible:true, dismissed:["old"]), "dismissed turn cannot revive on reopen")
    check(acceptsVoiceEvent(["turnId":"new","ready":true], visible:false, dismissed:["old"]), "fresh wake opens before audio")
    check(acceptsVoiceEvent(["turnId":"new","speechChunk":[:]], visible:true, dismissed:["old"]), "visible current speech accepted")
    check(acceptsConversationRequest(["action":"ask","conversationScope":"open","text":"打开 Motchi Hub"],catalog:[]), "open conversation works before discovery")
    check(acceptsConversationRequest(["action":"ask","conversationScope":"open","selection":"old-chat"],catalog:[]), "open conversation is not locked to an old selection")
    for action in ["replyQuestion","askApproval","decideApproval","sendAgentMessage","startTask","sendTurn"] {
        check(!acceptsConversationRequest(["action":action,"conversationScope":"open","selection":"missing"],catalog:[]), "open scope cannot bypass exact owner for \(action)")
        check(acceptsConversationRequest(["action":action,"selection":"live"],catalog:[["id":"live"]]), "connected owner retained for \(action)")
    }
    check(!acceptsConversationRequest(["action":"ask","conversationScope":"open","_questionExplanation":true],catalog:[]), "explanations keep exact owner")
    check(presentsVoice(["ready":true,"partial":true], attention:false, visible:false), "wake opens shortcut popup")
    check(!presentsVoice(["ready":true,"partial":true,"followup":true], attention:false, visible:false), "follow-up does not replay entrance")
    check(presentsVoice(["ready":true,"partial":true], attention:true, visible:false), "wake opens existing permission view")
    check(!presentsVoice(["text":"Answer"], attention:false, visible:false), "late voice answer must not reopen a dismissed conversation")
    check(!needsUserResponse(["status":"failed","managedReplyKey":"completed"]), "routine agent state does not request a user response")
    check(needsUserResponse(["questions":[["id":"q","canReply":true]]]), "question can open conversation")
    check(needsUserResponse(["approvals":[["id":"p","canDecide":false]]]), "unsupported approval retains its original review route")
    var attentionGate = AttentionPresentation()
    let q1: [String:Any] = ["id":"entry-q1", "sourceId":"question-one", "selection":"chat-a", "kind":"question", "dismissed":false]
    let q2: [String:Any] = ["id":"entry-q2", "sourceId":"question-two", "selection":"chat-a", "kind":"question", "dismissed":false]
    let approval: [String:Any] = ["id":"entry-p", "sourceId":"approval-one", "selection":"chat-b", "kind":"approval", "dismissed":false]
    let review: [String:Any] = ["id":"entry-review", "selection":"chat-a", "kind":"review"]
    func attentionSnapshot(_ rows: [[String:Any]], _ ready: [String]) -> [String:Any] {
        let items: [[String:Any]] = ["chat-a","chat-b"].map { selection in
            var item: [String:Any] = ["id":selection]
            for kind in ["question","approval"] {
                item[kind + "s"] = rows.filter { $0["selection"] as? String == selection && $0["kind"] as? String == kind }.map { ["id":$0["sourceId"] as? String ?? ""] }
            }
            return item
        }
        return ["items":items,"attentionInbox":["entries":rows], "notifications":["entryIds":ready,"interruptSelections":["chat-a","chat-b"]]]
    }
    let firstQuestion = attentionSnapshot([q1], ["entry-q1"])
    check(attentionGate.next(firstQuestion.merging(["items":[]]) { _,new in new }) == nil, "stale inbox history without a live catalog request cannot open")
    check(attentionGate.next(firstQuestion)?.selection == "chat-a", "new question opens its exact chat")
    check(attentionGate.next(firstQuestion) == nil, "queued snapshots cannot repeat an unacknowledged popup")
    check(attentionGate.dismiss(firstQuestion,selection:"chat-a") == ["entry-q1"], "close dismisses only the visible chat request")
    check(attentionGate.next(attentionSnapshot([], [])) == nil && attentionGate.next(firstQuestion) == nil, "source disappearance and stale reappearance do not reopen a dismissed question")
    check(attentionGate.next(attentionSnapshot([q1,review],["entry-review"])) == nil, "project review cannot reopen an older pending question")
    check(AttentionPresentation.requests(firstQuestion,selection:"chat-a").count == 1, "manual reopening retains the unanswered question")
    check(attentionGate.next(attentionSnapshot([q1,q2], ["entry-q1","entry-q2"]))?.ids == ["entry-q2"], "a new question in a dismissed chat still opens")
    check(attentionGate.dismiss(attentionSnapshot([q1,approval],[]),selection:"chat-a") == ["entry-q1"], "dismissal preserves another chat's unseen approval")
    check(attentionGate.next(attentionSnapshot([approval],["entry-p"]))?.selection == "chat-b", "unseen approval retains attention")
    var restartedGate = AttentionPresentation()
    check(restartedGate.next(attentionSnapshot([q1.merging(["dismissed":true]) { _,new in new }],["entry-q1"])) == nil, "persisted dismissal wins over stale notification policy after restart")
    let notice=noticePayload(["id":"chat","title":"Website","agentSource":"claude","agentName":"Claude Code","agentReply":["text":"Fixed the layout."]],kind:"complete")
    check(notice["agentSource"] as? String == "claude" && notice["message"] as? String == "Fixed the layout." && notice["selection"] as? String == "chat", "passive notice preserves exact source, work and conversation")
    check(!presentsHudNotice(["at":99.0,"islandAlert":false],now:100), "history-only HUD events must not create another popup")
    check(presentsHudNotice(["at":99.0,"islandAlert":true],now:100), "eligible HUD notices still use Motchi")
    check(!presentsHudNotice(["at":101.0,"islandAlert":true],now:100), "future event timestamps cannot trigger early notices")
    check(!presentsHudNotice(["at":Double.nan],now:100) && !presentsHudNotice(["at":0.0],now:120), "invalid and old HUD notices stay in history")
    check(!presentsVoice(["audioOnly":true], attention:false, visible:false), "audio receipt does not open popup")
    check(!presentsVoice(["ready":true,"partial":true], attention:false, visible:true), "repeated wake does not replay an open conversation")
    check(!presentsVoice(["dismissed":true], attention:false, visible:false), "a goodbye cannot reopen the popup")
    check(!presentsVoice(["text":"Answer"], attention:false, visible:true), "an answer updates the visible bubble in place")
    check(gesture.receive(time: 1.2, point: p, interval: 0.5), "double click")
    check(!gesture.receive(time: 1.3, point: p, interval: 0.5), "triple click must not repeat")
    gesture.reset()
    check(!gesture.receive(time: 2, point: p, interval: 0.5), "first slow click")
    check(!gesture.receive(time: 2.8, point: p, interval: 0.5), "slow clicks do not trigger")
    check(!gesture.receive(time: 3, point: NSPoint(x: 180, y: 100), interval: 0.5), "distant clicks do not trigger")
    check(gesture.receive(time: 3.1, point: NSPoint(x: 181, y: 100), interval: 0.5), "nearby pair triggers")
    gesture.reset()
    check(!gesture.receive(time: 4, point: p, interval: 0.5), "reset clears prior click")
    let screenArea = NSRect(x: -1440, y: 25, width: 1440, height: 875)
    let frame = trackingFrame(in: screenArea)
    check(frame.maxX == screenArea.maxX && frame.maxY == screenArea.maxY, "tracking pins to the selected display's top right")
    check(frame.width == 440 && frame.height == 195, "tracking is compact")
    check(screenArea.contains(frame), "tracking stays inside usable screen bounds")
    check(trackingFrame(in: NSRect(x: 0, y: 0, width: 320, height: 180)).size == NSSize(width: 320, height: 180), "small displays clamp the toast")
    var delivery = AnswerDelivery()
    delivery.begin(id: "one", selection: "project-a")
    check(!delivery.finish(id: "one", selection: "project-a"), "visible answers do not create a return popup")
    delivery.begin(id: "two", selection: "project-a"); delivery.dismiss()
    check(!delivery.finish(id: "two", selection: "project-b"), "a mismatched project cannot consume an answer notification")
    check(delivery.finish(id: "two", selection: "project-a"), "a dismissed question returns when its answer arrives")
    check(!delivery.finish(id: "two", selection: "project-a"), "duplicate answers do not reopen Motchi")
    delivery.begin(id: "three", selection: "project-a"); delivery.begin(id: "four", selection: "project-b"); delivery.dismiss()
    check(delivery.finish(id: "four", selection: "project-b") && delivery.finish(id: "three", selection: "project-a"), "concurrent replies retain their project routing")
    check(AnnouncementTiming.fadeStart(lifetime: AnnouncementTiming.lifetime) == 1.3, "announcement fade begins at 1.3 seconds")
    check(AnnouncementTiming.fadeStart(lifetime: AnnouncementTiming.lifetime) + AnnouncementTiming.fade == 1.5, "announcement lifetime includes fade and totals 1.5 seconds")
    check(voicePlaybackSpeed(nil) == 1 && voicePlaybackSpeed("1.25") == 1 && voicePlaybackSpeed(true) == 1, "missing or invalid speed uses normal playback")
    check(voicePlaybackSpeed(0.75) == 0.75 && voicePlaybackSpeed(1.25) == 1.25 && voicePlaybackSpeed(1.5) == 1.5, "supported playback speeds reach the native player")
    check(voicePlaybackSpeed(Double.nan) == 1 && voicePlaybackSpeed(0.5) == 1 && voicePlaybackSpeed(2) == 1, "invalid speed cannot stall or overdrive playback")
    let silence = Data(base64Encoded:"UklGRsQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YaAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")!
    let testPlayer = try AVAudioPlayer(data:silence)
    configureVoiceSpeed(testPlayer, speed:1.25)
    check(testPlayer.enableRate && testPlayer.rate == 1.25, "native audio player enables the chosen rate")
    configureVoiceSpeed(testPlayer, speed:1)
    check(testPlayer.rate == 1, "normal speed can be restored on the same player")
    let desktop=[NSRect(x:0,y:0,width:1000,height:700),NSRect(x:-800,y:0,width:800,height:600)]
    let off=Companion.clampedHudFrame(anchor:NSPoint(x:9000,y:-300),size:NSSize(width:480,height:620),screens:desktop)
    check(desktop[0].contains(off), "HUD recovers onto a connected display")
    let secondary=Companion.clampedHudFrame(anchor:NSPoint(x:-750,y:500),size:NSSize(width:292,height:72),screens:desktop)
    check(desktop[1].contains(secondary), "HUD keeps negative-coordinate secondary displays")
    let dockArea=NSRect(x:0,y:0,width:1200,height:800)
    for (rect,edge) in [(NSRect(x:0,y:300,width:292,height:72),"left"),(NSRect(x:908,y:300,width:292,height:72),"right"),(NSRect(x:400,y:728,width:292,height:72),"top"),(NSRect(x:400,y:0,width:292,height:72),"bottom"),(NSRect(x:400,y:300,width:72,height:292),"free")] {
        let snapped=Companion.snappedHudBar(rect,in:dockArea)
        check(snapped.0==edge && dockArea.contains(snapped.1),"HUD snaps to \(edge) within the display")
        check(snapped.1.width == (["left","right"].contains(edge) ? 64 : 128),"HUD orientation follows \(edge)")
        let expanded=Companion.expandedHudFrame(bar:snapped.1,dock:edge,height:620,screens:[dockArea])
        check(dockArea.contains(expanded) && expanded.contains(snapped.1),"Expanded \(edge) HUD preserves the island on screen")
        if edge == "left" { check(expanded.minX==snapped.1.minX,"Left dock opens inward") }
        if edge == "right" { check(expanded.maxX==snapped.1.maxX,"Right dock opens inward") }
        if edge == "bottom" { check(expanded.minY==snapped.1.minY,"Bottom dock opens above") }
        if edge == "top" { check(expanded.maxY==snapped.1.maxY,"Top dock opens below") }
    }
    let lowBar=NSRect(x:800,y:70,width:292,height:72)
    let wideBubble=Companion.expandedHudFrame(bar:lowBar,dock:"right",height:620,screens:[dockArea],panelWidth:960)
    check(wideBubble.width == min(960,dockArea.width) && dockArea.contains(wideBubble),"HUD width respects display bounds")
    let invalidWidth=Companion.expandedHudFrame(bar:lowBar,dock:"right",height:620,screens:[dockArea],panelWidth:Double.nan)
    check(invalidWidth.width == min(552,dockArea.width),"nonfinite HUD width uses safe native fallback")
    let lowExpanded=Companion.expandedHudFrame(bar:lowBar,dock:"free",height:620,screens:[dockArea])
    check(lowExpanded.minY==lowBar.minY && lowExpanded.contains(lowBar),"Low floating island opens above without overlap")
    let middleBar=NSRect(x:400,y:364,width:292,height:72)
    let middleExpanded=Companion.expandedHudFrame(bar:middleBar,dock:"free",height:620,screens:[dockArea])
    check(middleExpanded.maxY==middleBar.maxY && middleExpanded.height==436,"Mid-screen bubble shrinks to keep the island clear")
    let leftDisplay=NSRect(x:-1000,y:-120,width:1000,height:900)
    let leftBar=Companion.snappedHudBar(NSRect(x:-995,y:320,width:292,height:72),in:leftDisplay)
    let leftExpanded=Companion.expandedHudFrame(bar:leftBar.1,dock:leftBar.0,height:620,screens:[dockArea,leftDisplay])
    check(leftDisplay.contains(leftExpanded) && leftExpanded.contains(leftBar.1),"Docked expansion retains its secondary display")
    output("Native bridge, shortcut, HUD placement, answer delivery, announcement and voice-speed checks passed"); exit(0)
}
// Rendering our own scene provides deterministic visual QA without recording the desktop.
let renderPath = option("--render-preview")
if !renderPath.isEmpty {
    let folder = URL(fileURLWithPath: renderPath, isDirectory: true)
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    let scene = CompletionScene(frame: NSRect(x: 0, y: 0, width: 440, height: 210), title: "Website launch", preview: false, anchor: NSPoint(x: 72, y: 12))
    for step in 0...56 {
        let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 880, pixelsHigh: 420, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
        let context = NSGraphicsContext.current!.cgContext; context.scaleBy(x: 2, y: 2)
        NSColor(calibratedRed: 0.96, green: 0.97, blue: 0.93, alpha: 1).setFill(); NSBezierPath(rect: scene.bounds).fill()
        scene.progress = CGFloat(step) / 56; scene.draw(scene.bounds)
        NSGraphicsContext.restoreGraphicsState()
        try bitmap.representation(using: .png, properties: [:])!.write(to: folder.appendingPathComponent(String(format: "frame-%02d.png", step)))
    }
    output("Rendered 57 slow-reveal frames: \(renderPath)"); exit(0)
}

let projectPath = option("--project")
guard !projectPath.isEmpty else { output("Missing --project"); exit(1) }
// Replacement is scoped to this project's own Progress Pet/Progress Dog processes.
if flag("--replace") {
    let _ = NSApplication.shared
    let prefix = option("--replace-prefix")
    if prefix == "local.progress-pet.hub" {
        let previous = NSWorkspace.shared.runningApplications.filter { app in
            guard app.processIdentifier != getpid(), let id = app.bundleIdentifier else { return false }
            return id.hasPrefix("local.progress-pet.hub.") || id.hasPrefix("local.progress-pet.completion.p")
        }
        previous.forEach { _ = $0.terminate() }
        let deadline = Date().addingTimeInterval(5)
        while previous.contains(where: { !$0.isTerminated }) && Date() < deadline { RunLoop.current.run(until: Date().addingTimeInterval(0.1)) }
    }
}
var lockDescriptor: Int32 = -1
if !flag("--preview") {
    let lockPath = option("--lock")
    try? FileManager.default.createDirectory(at: URL(fileURLWithPath: lockPath).deletingLastPathComponent(), withIntermediateDirectories: true)
    lockDescriptor = open(lockPath, O_CREAT | O_RDWR, S_IRUSR | S_IWUSR)
    guard lockDescriptor >= 0, flock(lockDescriptor, LOCK_EX | LOCK_NB) == 0 else { output("A Completion Pet watcher is already running for this project."); exit(0) }
    try? FileManager.default.removeItem(atPath: lockPath + ".stop")
}
signal(SIGPIPE, SIG_IGN)
let app = NSApplication.shared; app.setActivationPolicy(.accessory)
let companion = Companion(project: URL(fileURLWithPath: projectPath, isDirectory: true))
app.delegate = companion; app.run()
