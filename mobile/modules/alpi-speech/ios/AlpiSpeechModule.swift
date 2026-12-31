import AVFoundation
import AlpiSpeechCore
import ExpoModulesCore

private func take(_ text: UnsafeMutablePointer<CChar>?) -> String? {
  guard let text else { return nil }
  defer { alpi_speech_text_free(text) }
  return String(cString: text)
}

private final class Recording {
  let id: Int
  private let lock = NSLock()
  private var handle: OpaquePointer?
  private var cancelled = false

  init?(id: Int, root: String, language: String, rate: Double) {
    guard let handle = alpi_speech_start(root, language, 0, UInt32(rate), 1) else { return nil }
    self.id = id
    self.handle = handle
  }

  func use(_ body: (OpaquePointer) -> Void) {
    lock.lock()
    defer { lock.unlock() }
    if let handle, !cancelled { body(handle) }
  }

  func cancel() {
    lock.lock()
    cancelled = true
    lock.unlock()
  }

  // The reader owns the handle: it is freed here, once, when no push can still be using it.
  func read(_ emit: @escaping (String) -> Void) {
    guard let reading = handle else { return }
    Thread.detachNewThread { [self] in
      while true {
        let event = take(alpi_speech_next(reading, 200))
        lock.lock()
        let gone = cancelled
        lock.unlock()
        if gone { break }
        guard let event else { continue }
        emit(event)
        if event.contains("\"type\":\"done\"") || event.contains("\"type\":\"error\"") || event.contains("\"type\":\"end\"") { break }
      }
      lock.lock()
      handle = nil
      lock.unlock()
      alpi_speech_free(reading)
    }
  }
}

public final class AlpiSpeechModule: Module {
  private let control = DispatchQueue(label: "com.alpi.speech")
  private var engine: AVAudioEngine?
  private var recording: Recording?
  private var observers: [NSObjectProtocol] = []
  private var nextId = 1

  public func definition() -> ModuleDefinition {
    Name("AlpiSpeech")
    Events("speech", "level", "interrupted")

    Constant("supported") { true }

    AsyncFunction("plan") { (language: String, locale: String) -> String in
      take(alpi_speech_plan(try self.root(), language, locale)) ?? "{}"
    }

    AsyncFunction("install") { (name: String, file: URL) in
      if let error = take(alpi_speech_install(try self.root(), name, file.path)) {
        throw Exception(name: "SpeechInstall", description: error)
      }
    }

    AsyncFunction("start") { (language: String) -> Int in
      try self.control.sync {
        do {
          return try self.start(language)
        } catch {
          self.releaseSession()
          throw error
        }
      }
    }

    AsyncFunction("finish") {
      self.control.sync {
        self.stopAudio()
        self.recording?.use { alpi_speech_finish($0) }
      }
    }

    AsyncFunction("retry") {
      self.control.sync { self.recording?.use { alpi_speech_retry($0) } }
    }

    AsyncFunction("cancel") {
      self.control.sync { self.cancel() }
    }

    OnDestroy {
      self.control.sync { self.cancel() }
    }
  }

  private func root() throws -> String {
    var dir = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true).appendingPathComponent("speech", isDirectory: true)
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    var values = URLResourceValues()
    values.isExcludedFromBackup = true
    try? dir.setResourceValues(values)
    return dir.path
  }

  private func start(_ language: String) throws -> Int {
    cancel()
    let session = AVAudioSession.sharedInstance()
    try session.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker])
    try session.setActive(true)
    let engine = AVAudioEngine()
    let format = engine.inputNode.outputFormat(forBus: 0)
    guard format.sampleRate > 0, format.channelCount > 0 else {
      throw Exception(name: "SpeechMicrophone", description: "the microphone is not available")
    }
    guard let recording = Recording(id: nextId, root: try root(), language: language, rate: format.sampleRate) else {
      throw Exception(name: "SpeechStart", description: "the speech engine did not start")
    }
    nextId += 1
    let id = recording.id
    engine.inputNode.installTap(onBus: 0, bufferSize: 4096, format: format) { [weak self] buffer, _ in
      guard let samples = buffer.floatChannelData?[0] else { return }
      let n = Int(buffer.frameLength)
      recording.use { alpi_speech_push($0, samples, n) }
      var peak: Float = 0
      for i in 0..<n { peak = max(peak, abs(samples[i])) }
      self?.sendEvent("level", ["id": id, "peak": peak])
    }
    do {
      try engine.start()
    } catch {
      engine.inputNode.removeTap(onBus: 0)
      recording.cancel()
      recording.read { _ in }
      throw error
    }
    self.engine = engine
    self.recording = recording
    let center = NotificationCenter.default
    let interrupted: (Notification) -> Void = { [weak self] _ in self?.sendEvent("interrupted", ["id": id]) }
    observers = [
      center.addObserver(forName: AVAudioSession.interruptionNotification, object: session, queue: nil, using: interrupted),
      center.addObserver(forName: .AVAudioEngineConfigurationChange, object: engine, queue: nil, using: interrupted),
    ]
    recording.read { [weak self] event in self?.sendEvent("speech", ["id": id, "event": event]) }
    return id
  }

  private func stopAudio() {
    observers.forEach(NotificationCenter.default.removeObserver)
    observers = []
    guard let engine else { return }
    engine.inputNode.removeTap(onBus: 0)
    engine.stop()
    self.engine = nil
    releaseSession()
  }

  private func releaseSession() {
    try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
  }

  private func cancel() {
    stopAudio()
    recording?.cancel()
    recording = nil
  }
}
