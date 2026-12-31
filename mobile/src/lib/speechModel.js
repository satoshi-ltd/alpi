import AlpiSpeech from '../../modules/alpi-speech';

export const CANCELLED = 'cancelled';

// Downloads what the engine says it is missing for a language. `job.cancel()` stops it and rejects with CANCELLED.
export function fetchSpeechModel(files, onProgress = () => {}) {
  const job = { cancelled: false, running: null };
  const total = files.reduce((n, f) => n + f.bytes, 0);
  let done = 0;
  const stopIfCancelled = () => { if (job.cancelled) throw new Error(CANCELLED); };
  const run = async () => {
    const fs = await import('expo-file-system/legacy');
    for (const file of files) {
      stopIfCancelled();
      const target = `${fs.cacheDirectory}speech-${Date.now()}-${Math.random().toString(36).slice(2)}.gz`;
      try {
        job.running = fs.createDownloadResumable(file.url, target, {}, ({ totalBytesWritten }) => {
          if (!job.cancelled) onProgress(Math.min(1, (done + totalBytesWritten) / total));
        });
        let out;
        try {
          out = await job.running.downloadAsync();
        } catch (e) {
          stopIfCancelled();
          throw new Error(`cannot download the speech model: ${e?.message ?? e}`);
        }
        stopIfCancelled();
        if (out?.status !== 200) throw new Error(`cannot download the speech model: status ${out?.status}`);
        await AlpiSpeech.install(file.name, target);
        done += file.bytes;
        onProgress(Math.min(1, done / total));
      } finally {
        job.running = null;
        await fs.deleteAsync(target, { idempotent: true }).catch(() => {});
      }
    }
  };
  const promise = run();
  return {
    promise,
    cancel: () => {
      job.cancelled = true;
      job.running?.cancelAsync().catch(() => {});
    },
  };
}

export async function speechPlan(language = '', locale = '') {
  const plan = JSON.parse(await AlpiSpeech.plan(language, locale));
  if (plan.error) throw new Error(plan.error);
  return plan;
}

export default AlpiSpeech;
