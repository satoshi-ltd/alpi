package expo.modules.alpispeech

internal object SpeechCore {
  val loaded: Boolean = try {
    System.loadLibrary("alpispeech")
    true
  } catch (e: UnsatisfiedLinkError) {
    false
  }

  @JvmStatic external fun start(models: ByteArray, state: ByteArray, locale: ByteArray, rate: Int): Long
  @JvmStatic external fun push(handle: Long, samples: FloatArray, n: Int)
  @JvmStatic external fun finish(handle: Long)
  @JvmStatic external fun next(handle: Long, wait: Int): ByteArray?
  @JvmStatic external fun free(handle: Long)
}
