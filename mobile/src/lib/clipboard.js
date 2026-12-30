export async function copyText(text) {
  try {
    const Clipboard = await import('expo-clipboard');
    return (await Clipboard.setStringAsync(String(text ?? ''))) !== false;
  } catch {
    return false;
  }
}
