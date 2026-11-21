import AVFoundation
import Foundation

// Private child of the desktop companion. Raw PCM goes only to the parent
// process, never a file, socket or cloud service. Termination closes capture.
func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data(message.utf8)); exit(1)
}
let startup = Date()
func phase(_ name: String, _ fields: [String: Any] = [:]) {
    var value: [String: Any] = fields
    value["phase"] = name; value["elapsedMs"] = Int(Date().timeIntervalSince(startup) * 1000)
    if let data = try? JSONSerialization.data(withJSONObject: value) {
        FileHandle.standardError.write(data); FileHandle.standardError.write(Data([10]))
    }
}
let permission = AVCaptureDevice.authorizationStatus(for: .audio)
if permission == .notDetermined {
    let lock = NSLock()
    var result: Bool?
    AVCaptureDevice.requestAccess(for: .audio) { allowed in
        lock.lock(); result = allowed; lock.unlock()
    }
    // Authorization can need the main run loop. Blocking it on a semaphore
    // left the helper alive without audio while macOS resolved consent.
    let deadline = Date().addingTimeInterval(25)
    while Date() < deadline {
        lock.lock(); let resolved = result; lock.unlock()
        if let allowed = resolved {
            if !allowed { fail("Allow Motchi microphone access in macOS System Settings → Privacy & Security → Microphone.") }
            break
        }
        RunLoop.current.run(until: Date().addingTimeInterval(0.05))
    }
    lock.lock(); let allowed = result; lock.unlock()
    if allowed != true { fail("Mac microphone authorization is waiting. Unlock the Mac, then tap Talk again.") }
} else if permission != .authorized {
    fail("Allow Motchi microphone access in macOS System Settings → Privacy & Security → Microphone.")
}
let engine = AVAudioEngine()
let input = engine.inputNode
// Mic and speaker share one VoiceProcessingIO engine: the AEC receives the
// actual playback reference. If unsupported, preserve raw input and report it.
var echoReady = false
if !CommandLine.arguments.contains("--raw") {
    do {
        try input.setVoiceProcessingEnabled(true)
        input.isVoiceProcessingAGCEnabled = false
        echoReady = input.isVoiceProcessingEnabled
    } catch { try? input.setVoiceProcessingEnabled(false) }
}
phase("echoReady", ["enabled": echoReady])
let player = AVAudioPlayerNode()
let pitch = AVAudioUnitTimePitch()
let speakerFormat = AVAudioFormat(standardFormatWithSampleRate: 24000, channels: 1)!
engine.attach(player); engine.attach(pitch)
engine.connect(player, to: pitch, format: speakerFormat)
engine.connect(pitch, to: engine.mainMixerNode, format: speakerFormat)
var ticket = "", sequence = 0, pending = 0
var ended = false, started = false
var buffered = 0.0, firstDuration = 0.0, firstAt = 0.0
func stopPlayback() {
    ticket = ""; player.stop(); pending = 0; ended = false; started = false
    sequence = 0; buffered = 0; firstDuration = 0; firstAt = 0
}
func completed(_ exact: String) {
    guard ticket == exact else { return }
    stopPlayback(); phase("playbackFinished", ["ticket": exact])
}
func command(_ value: [String: Any]) {
    if value["action"] as? String == "stop" { stopPlayback(); return }
    guard echoReady, let exact = value["ticket"] as? String, exact.count < 500,
          let chunk = value["chunk"] as? [String: Any], let index = chunk["sequence"] as? Int else { return }
    if index == 0 && chunk["final"] as? Bool != true {
        stopPlayback(); ticket = exact
        pitch.rate = Float(min(1.35, max(0.75, value["speed"] as? Double ?? 1)))
    }
    guard exact == ticket, index == sequence, !ended else { return }
    if chunk["final"] as? Bool == true {
        if chunk["failed"] as? Bool == true { completed(exact); return }
        ended = true
    } else {
        guard chunk["sampleRate"] as? Int == 24000, let encoded = chunk["pcm"] as? String,
              let data = Data(base64Encoded: encoded), data.count > 0, data.count <= 480000, data.count % 2 == 0,
              let buffer = AVAudioPCMBuffer(pcmFormat: speakerFormat, frameCapacity: AVAudioFrameCount(data.count / 2)),
              let samples = buffer.floatChannelData?[0] else { completed(exact); return }
        buffer.frameLength = AVAudioFrameCount(data.count / 2)
        data.withUnsafeBytes { raw in
            for i in 0..<Int(buffer.frameLength) { samples[i] = Float(Int16(littleEndian: raw.loadUnaligned(fromByteOffset: i*2, as: Int16.self))) / 32768 }
        }
        let seconds = Double(buffer.frameLength)/24000
        if firstAt == 0 { firstAt = ProcessInfo.processInfo.systemUptime; firstDuration = seconds }
        sequence += 1; pending += 1; buffered += seconds
        player.scheduleBuffer(buffer, completionCallbackType: .dataPlayedBack) { _ in
            DispatchQueue.main.async {
                guard ticket == exact else { return }
                pending -= 1
                if ended && pending == 0 { completed(exact) }
            }
        }
    }
    let rate = (buffered-firstDuration)/max(0.001,ProcessInfo.processInfo.systemUptime-firstAt)
    if !started && pending > 0 && (ended || buffered >= 5.12*Double(max(1,pitch.rate)) && rate >= Double(pitch.rate)*1.35) {
        started = true; player.play(); phase("playbackStarted", ["ticket": exact])
    }
    if ended && pending == 0 { completed(exact) }
}
// stdin carries bounded audio commands; stdout remains PCM-only. EOF retires
// the child so an exited parent cannot leave capture or playback running.
DispatchQueue.global(qos: .userInitiated).async {
    while let line = readLine() {
        guard line.utf8.count < 700000, let data = line.data(using: .utf8),
              let value = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { continue }
        DispatchQueue.main.async { command(value) }
    }
    DispatchQueue.main.async { stopPlayback(); engine.stop(); exit(0) }
}
let source = input.outputFormat(forBus: 0)
guard source.sampleRate > 0, source.channelCount > 0,
      let output = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000, channels: 1, interleaved: true),
      let converter = AVAudioConverter(from: source, to: output) else { fail("The Mac has no available microphone input.") }
converter.primeMethod = .none
var firstInput = true
var firstPCM = true
input.installTap(onBus: 0, bufferSize: 1024, format: source) { buffer, _ in
    if firstInput { firstInput = false; phase("inputCallback") }
    let capacity = AVAudioFrameCount(Double(buffer.frameLength) * 16000 / source.sampleRate + 32)
    guard let converted = AVAudioPCMBuffer(pcmFormat: output, frameCapacity: capacity) else { return }
    var supplied = false
    var error: NSError?
    converter.convert(to: converted, error: &error) { _, status in
        if supplied { status.pointee = .noDataNow; return nil }
        supplied = true; status.pointee = .haveData; return buffer
    }
    if error == nil, let samples = converted.int16ChannelData?[0], converted.frameLength > 0 {
        if firstPCM { firstPCM = false; phase("pcmReady") }
        FileHandle.standardOutput.write(Data(bytes: samples, count: Int(converted.frameLength) * 2))
    }
}
engine.prepare()
do { try engine.start() } catch { fail("Mac microphone could not start: \(error.localizedDescription)") }
phase("engineStarted")
RunLoop.main.run()
