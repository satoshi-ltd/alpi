#ifndef ALPI_SPEECH_H
#define ALPI_SPEECH_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct Dictation Dictation;
char *alpi_speech_plan(const char *root, const char *language, const char *locale);
char *alpi_speech_install(const char *root, const char *name, const char *gz);
Dictation *alpi_speech_start(const char *root, const char *language, int32_t fixed, uint32_t rate, int32_t live);
void alpi_speech_push(const Dictation *d, const float *samples, size_t n);
void alpi_speech_finish(const Dictation *d);
void alpi_speech_retry(const Dictation *d);
char *alpi_speech_next(const Dictation *d, uint32_t wait_ms);
void alpi_speech_free(Dictation *d);
void alpi_speech_text_free(char *s);
#ifdef __cplusplus
}
#endif
#endif
