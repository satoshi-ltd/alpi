package expo.modules.alpispeech

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Process
import expo.modules.kotlin.exception.CodedException
import expo.modules.kotlin.exception.Exceptions
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File
import kotlin.concurrent.thread
import kotlin.math.abs
import kotlin.math.max

private const val RATE = 16_000
private const val BLOCK = 1_600
private const val MODELS = "alpi-speech"

private class SpeechException(message: String) : CodedException("ERR_SPEECH", message, null)

private class Recording(val id: Int, private var handle: Long) {
  private var cancelled = false

  @Synchronized
  fun use(body: (Long) -> Unit) {
    if (handle != 0L && !cancelled) body(handle)
  }

  @Synchronized
  fun cancel() {
    cancelled = true
  }

  @Synchronized
  private fun gone() = cancelled

  // The reader owns the handle: it is freed here, once, when no push can still be using it.
  fun read(emit: (String) -> Unit) {
    val reading = handle
    thread(name = "alpi-speech-events") {
      while (true) {
        val event = SpeechCore.next(reading, 200)?.decodeToString()
        if (gone()) break
        if (event == null) continue
        emit(event)
        if (listOf("done", "error", "end").any { event.contains("\"type\":\"$it\"") }) break
      }
      synchronized(this) { handle = 0L }
      SpeechCore.free(reading)
    }
  }
}

private class Microphone(private val record: AudioRecord) {
  @Volatile private var running = true
  private var worker: Thread? = null

  fun run(onBlock: (FloatArray, Int) -> Unit, onLost: () -> Unit) {
    worker = thread(name = "alpi-speech-mic") {
      Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_AUDIO)
      val block = FloatArray(BLOCK)
      while (running) {
        val n = record.read(block, 0, BLOCK, AudioRecord.READ_BLOCKING)
        if (n < 0) {
          if (running) onLost()
          break
        }
        if (n > 0) onBlock(block, n)
      }
    }
  }

  fun stop() {
    running = false
    runCatching { record.stop() }
    worker?.join(500)
    record.release()
  }
}

class AlpiSpeechModule : Module() {
  private val control = Any()
  private var microphone: Microphone? = null
  private var recording: Recording? = null
  private var nextId = 1

  override fun definition() = ModuleDefinition {
    Name("AlpiSpeech")
    Events("speech", "level", "interrupted")

    Constant("supported") { SpeechCore.loaded }

    AsyncFunction("start") { locale: String -> synchronized(control) { start(locale) } }

    AsyncFunction("finish") {
      synchronized(control) {
        stopMicrophone()
        recording?.use { SpeechCore.finish(it) }
      }
      Unit
    }

    AsyncFunction("cancel") { synchronized(control) { cancel() } }

    OnDestroy { synchronized(control) { cancel() } }
  }

  private val context get() = appContext.reactContext ?: throw Exceptions.ReactContextLost()

  private fun files(): File = File(context.noBackupFilesDir, "speech").apply { mkdirs() }

  // The engine maps files and an asset is not one: they are copied out once per installed version.
  private fun models(root: File): File {
    val version = context.packageManager.getPackageInfo(context.packageName, 0).lastUpdateTime
    val ready = File(root, "models-$version")
    if (ready.isDirectory) return ready
    root.listFiles { f -> f.name.startsWith("models-") }?.forEach { it.deleteRecursively() }
    val part = File(root, "models-part").apply { mkdirs() }
    for (name in context.assets.list(MODELS).orEmpty()) {
      context.assets.open("$MODELS/$name").use { from -> File(part, name).outputStream().use { from.copyTo(it) } }
    }
    if (!part.renameTo(ready)) throw SpeechException("cannot unpack the speech model")
    return ready
  }

  @SuppressLint("MissingPermission")
  private fun start(locale: String): Int {
    cancel()
    val state = files()
    val models = models(state)
    val least = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_FLOAT)
    if (least <= 0) throw SpeechException("the microphone is not available")
    val record = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_FLOAT, max(least, BLOCK * 4 * 8))
    if (record.state != AudioRecord.STATE_INITIALIZED) {
      record.release()
      throw SpeechException("the microphone is not available")
    }
    val handle = try {
      record.startRecording()
      if (record.recordingState != AudioRecord.RECORDSTATE_RECORDING) throw SpeechException("the microphone is in use")
      SpeechCore.start(models.path.toByteArray(), state.path.toByteArray(), locale.toByteArray(), RATE).also { if (it == 0L) throw SpeechException("the speech engine did not start") }
    } catch (e: Exception) {
      record.release()
      throw e
    }
    val id = nextId++
    val current = Recording(id, handle)
    recording = current
    current.read { sendEvent("speech", mapOf("id" to id, "event" to it)) }
    microphone = Microphone(record).also { mic ->
      mic.run(
        onBlock = { samples, n ->
          current.use { SpeechCore.push(it, samples, n) }
          var peak = 0f
          for (i in 0 until n) peak = max(peak, abs(samples[i]))
          sendEvent("level", mapOf("id" to id, "peak" to peak))
        },
        onLost = { sendEvent("interrupted", mapOf("id" to id)) },
      )
    }
    return id
  }

  private fun stopMicrophone() {
    microphone?.stop()
    microphone = null
  }

  private fun cancel() {
    stopMicrophone()
    recording?.cancel()
    recording = null
  }
}
