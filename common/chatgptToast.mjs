export function signedOutToast(result, profile) {
  const left = result?.model_cleared ? `@${profile} has no model.` : undefined;
  if (result?.revoked === false) {
    return { title: "Signed out here only", hint: ["Remove alpi in ChatGPT settings.", left].filter(Boolean).join(" "), kind: "warning", persistent: true };
  }
  return left ? { title: "Signed out", hint: left, kind: "success" } : { title: "Signed out", kind: "success" };
}
