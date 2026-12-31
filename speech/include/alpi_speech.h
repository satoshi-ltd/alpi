#ifndef ALPI_SPEECH_H
#define ALPI_SPEECH_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct Dictation Dictation;
Dictation *alpi_speech_start(const char *models, const char *state, const char *language, const char *locale, uint32_t rate, int32_t live, char **error);
void alpi_speech_push(const Dictation *d, const float *samples, size_t n);
void alpi_speech_finish(const Dictation *d);
char *alpi_speech_next(const Dictation *d, uint32_t wait_ms);
void alpi_speech_free(Dictation *d);
void alpi_speech_text_free(char *s);
#ifdef __cplusplus
}
#endif
#endif
