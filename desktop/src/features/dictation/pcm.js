export function toBase64Pcm(blocks) {
  const total = blocks.reduce((n, b) => n + b.length, 0);
  const bytes = new Uint8Array(total * 2);
  const view = new DataView(bytes.buffer);
  let at = 0;
  for (const b of blocks) {
    for (const v of b) {
      view.setInt16(at, Math.max(-32768, Math.min(32767, Math.round(v * 32768))), true);
      at += 2;
    }
  }
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
}

export function peakOf(block) {
  let peak = 0;
  for (const v of block) peak = Math.max(peak, Math.abs(v));
  return Math.min(1, peak * 2);
}
