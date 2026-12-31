#include <jni.h>
#include <stdlib.h>
#include <string.h>

#include "alpi_speech.h"

#define EXPORT(result, name) JNIEXPORT result JNICALL Java_expo_modules_alpispeech_SpeechCore_##name

// Bytes, not NewStringUTF: JNI strings are modified UTF-8 and break on characters outside the basic plane.
static char *take(JNIEnv *env, jbyteArray bytes) {
  jsize n = bytes ? (*env)->GetArrayLength(env, bytes) : 0;
  char *s = malloc((size_t)n + 1);
  if (!s) return NULL;
  if (n) (*env)->GetByteArrayRegion(env, bytes, 0, n, (jbyte *)s);
  s[n] = 0;
  return s;
}

static jbyteArray give(JNIEnv *env, char *s) {
  if (!s) return NULL;
  jsize n = (jsize)strlen(s);
  jbyteArray out = (*env)->NewByteArray(env, n);
  if (out) (*env)->SetByteArrayRegion(env, out, 0, n, (const jbyte *)s);
  alpi_speech_text_free(s);
  return out;
}

EXPORT(jbyteArray, plan)(JNIEnv *env, jclass c, jbyteArray root, jbyteArray language, jbyteArray locale) {
  char *a = take(env, root), *b = take(env, language), *d = take(env, locale);
  jbyteArray out = give(env, alpi_speech_plan(a, b, d));
  free(a), free(b), free(d);
  return out;
}

EXPORT(jbyteArray, install)(JNIEnv *env, jclass c, jbyteArray root, jbyteArray name, jbyteArray gz) {
  char *a = take(env, root), *b = take(env, name), *d = take(env, gz);
  jbyteArray out = give(env, alpi_speech_install(a, b, d));
  free(a), free(b), free(d);
  return out;
}

EXPORT(jlong, start)(JNIEnv *env, jclass c, jbyteArray root, jbyteArray language, jint rate) {
  char *a = take(env, root), *b = take(env, language);
  Dictation *d = alpi_speech_start(a, b, 0, (uint32_t)rate, 1);
  free(a), free(b);
  return (jlong)(intptr_t)d;
}

EXPORT(void, push)(JNIEnv *env, jclass c, jlong handle, jfloatArray samples, jint n) {
  jfloat *x = (*env)->GetFloatArrayElements(env, samples, NULL);
  if (!x) return;
  alpi_speech_push((const Dictation *)(intptr_t)handle, x, (size_t)n);
  (*env)->ReleaseFloatArrayElements(env, samples, x, JNI_ABORT);
}

EXPORT(void, finish)(JNIEnv *env, jclass c, jlong handle) { alpi_speech_finish((const Dictation *)(intptr_t)handle); }

EXPORT(void, retry)(JNIEnv *env, jclass c, jlong handle) { alpi_speech_retry((const Dictation *)(intptr_t)handle); }

EXPORT(jbyteArray, next)(JNIEnv *env, jclass c, jlong handle, jint wait) {
  return give(env, alpi_speech_next((const Dictation *)(intptr_t)handle, (uint32_t)wait));
}

EXPORT(void, free)(JNIEnv *env, jclass c, jlong handle) { alpi_speech_free((Dictation *)(intptr_t)handle); }
