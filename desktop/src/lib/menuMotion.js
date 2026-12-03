export function menuMotion(direction, align) {
  const up = direction === "up";
  return { "--menu-dy": up ? "4px" : "-4px", transformOrigin: `${up ? "bottom" : "top"} ${align}` };
}
