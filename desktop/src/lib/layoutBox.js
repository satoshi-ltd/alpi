function offsetOf(el) {
  let top = 0;
  let left = 0;
  for (let n = el; n; n = n.offsetParent) {
    top += (n.offsetTop || 0) + (n === el ? 0 : n.clientTop || 0);
    left += (n.offsetLeft || 0) + (n === el ? 0 : n.clientLeft || 0);
  }
  return { top, left };
}

export function layoutBox(el, root) {
  const a = offsetOf(el);
  const b = offsetOf(root);
  b.top += root.clientTop || 0;
  b.left += root.clientLeft || 0;
  return { top: a.top - b.top, left: a.left - b.left, width: el.offsetWidth, height: el.offsetHeight };
}
