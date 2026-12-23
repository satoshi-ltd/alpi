export const SETTINGS_SECTIONS = [
  { id: "overview", label: "Overview" },
  { id: "abilities", label: "Abilities" },
  { id: "safety", label: "Safety" },
  { id: "peers", label: "Peers", keywords: "ALP" },
  { id: "machine", label: "Machine" },
];

export function settingsSection(id) {
  const found = SETTINGS_SECTIONS.find((section) => section.id === id);
  if (!found) throw new Error(`unknown settings section ${id}`);
  return found;
}
