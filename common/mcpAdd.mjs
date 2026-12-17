export function mcpAddedToast(name, result) {
  const warnings = Array.isArray(result?.warnings) ? result.warnings.filter((w) => typeof w === "string" && w.trim()) : [];
  if (warnings.length === 0) return { title: "MCP server added", hint: name, kind: "success" };
  return { title: `${name} added without the malware check`, hint: "The lookup could not be reached. To check it later, remove it and add it again with its env values.", kind: "info" };
}
