import { navigateMenu } from "../lib/menuNavigation.js";
import { OverlayScope, useInsideOverlay, useOverlay } from "../hooks/useOverlay.js";
import useExit from "../hooks/useExit.js";
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CaretIcon } from "./icons.jsx";
import Eyebrow from "./Eyebrow.jsx";
import { MenuCheck, menuRowClass } from "./Menu.jsx";
import styles from "./Dropdown.module.css";
import { restingRect } from "../lib/press.js";

export default function Dropdown({
  trigger,
  direction = "down",
  align = "right",
  width = 280,
  variant = "default",
  searchable = false,
  searchPlaceholder = "Find…",
  query = "",
  onQueryChange,
  onOpenChange,
  portal = false,
  fullWidth = false,
  disabled = false,
  "aria-label": ariaLabel,
  children,
}) {
  const [open, setOpen] = useState(false);
  // A modal body scrolls and clips, so a menu inside any overlay always escapes through the portal.
  const portaled = portal || useInsideOverlay();
  const menuId = useId();
  const [resolved, setResolved] = useState({ direction, align, ready: false });
  const ref = useRef(null);
  const triggerRef = useRef(null);
  const menuRef = useRef(null);
  const onOpenChangeRef = useRef(onOpenChange);
  const isTop = useOverlay({ open, onClose: () => setOpen(false), ref: menuRef });
  const { mounted, closing } = useExit(open);

  useEffect(() => {
    onOpenChangeRef.current = onOpenChange;
  }, [onOpenChange]);

  useEffect(() => {
    function onClick(e) {
      const inTrigger = ref.current && ref.current.contains(e.target);
      const inMenu = menuRef.current && menuRef.current.contains(e.target);
      if (isTop() && !inTrigger && !inMenu) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("mousedown", onClick);
    };
  }, [open]);

  useEffect(() => {
    onOpenChangeRef.current?.(open);
  }, [open]);

  useEffect(() => {
    if (!mounted) setResolved((r) => ({ ...r, ready: false }));
  }, [mounted]);

  useLayoutEffect(() => {
    if (!open || !triggerRef.current || !menuRef.current) return;
    const t = restingRect(triggerRef.current);
    const m = { width: menuRef.current.offsetWidth, height: menuRef.current.offsetHeight };
    const vh = window.innerHeight;
    const vw = window.innerWidth;
    const margin = 12;

    let dir = direction;
    const fitsBelow = t.bottom + m.height + margin <= vh;
    const fitsAbove = t.top - m.height - margin >= 0;
    if (dir === "down" && !fitsBelow && fitsAbove) dir = "up";
    if (dir === "up" && !fitsAbove && fitsBelow) dir = "down";

    let al = align;
    const fitsRight = t.left + m.width + margin <= vw;
    const fitsLeft = t.right - m.width - margin >= 0;
    if (al === "left" && !fitsRight && fitsLeft) al = "right";
    if (al === "right" && !fitsLeft && fitsRight) al = "left";

    const top = dir === "up" ? t.top - m.height - 6 : t.bottom + 6;
    const left = al === "left" ? t.left : t.right - m.width;

    setResolved({
      direction: dir,
      align: al,
      ready: true,
      top,
      left,
      triggerWidth: t.width,
    });
  }, [open, direction, align, portaled]);

  useEffect(() => {
    if (open && resolved.ready) {
      menuRef.current?.querySelector(searchable ? "input" : "button:not(:disabled)")?.focus();
    }
  }, [open, searchable, resolved.ready]);

  const close = () => setOpen(false);
  const dir = resolved.ready ? resolved.direction : direction;
  const al = resolved.ready ? resolved.align : align;

  const menuWidth = fullWidth ? "100%" : width;
  const motion = { "--menu-dy": dir === "up" ? "4px" : "-4px", transformOrigin: `${dir === "up" ? "bottom" : "top"} ${al}` };
  const menu =
    mounted && (
      <div
        ref={menuRef}
        id={menuId}
        role="menu"
        inert={closing || undefined}
        onKeyDown={(event) => navigateMenu(event, menuRef.current)}
        className={`${closing ? "anim-menu-out" : "anim-menu"} ${styles.menu} ${searchable ? styles.menuLarge : ""} ${portaled ? styles.menuPortal : ""}`}
        style={
          portaled
            ? {
                ...motion,
                width: fullWidth ? (resolved.triggerWidth ?? width) : width,
                top: resolved.top ?? 0,
                left: resolved.left ?? 0,
                visibility: resolved.ready ? "visible" : "hidden",
              }
            : {
                ...motion,
                width: menuWidth,
                [dir === "up" ? "bottom" : "top"]: "calc(100% + 6px)",
                [al]: 0,
                visibility: resolved.ready ? "visible" : "hidden",
              }
        }
      >
        {searchable && (
          <div className={styles.searchWrap}>
            <input
              className={styles.search}
              placeholder={searchPlaceholder}
              aria-label={searchPlaceholder}
              value={query}
              onChange={(e) => onQueryChange?.(e.target.value)}
            />
          </div>
        )}
        <div className={styles.list}>
          {typeof children === "function" ? children({ close }) : children}
        </div>
      </div>
    );

  return (
    <div className={`${styles.wrap} ${fullWidth ? styles.wrapFull : ""}`.trim()} ref={ref}>
      <button
        type="button"
        ref={triggerRef}
        className={`${styles.trigger} ${variantClass(variant)} ${open ? styles.triggerOpen : ""}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-label={ariaLabel}
        disabled={disabled}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            setOpen(true);
          }
        }}
        onClick={() => setOpen((v) => !v)}
      >
        {trigger.leading && (
          <span className={styles.leading}>{trigger.leading}</span>
        )}
        {trigger.caption ? (
          <span className={styles.labelStack}>
            <span className={styles.label}>{trigger.label}</span>
            <span className={styles.caption}>{trigger.caption}</span>
          </span>
        ) : (
          <span className={styles.label}>{trigger.label}</span>
        )}
        {trigger.trailing && (
          <span className={styles.triggerTrailing}>{trigger.trailing}</span>
        )}
        <CaretIcon className={styles.caret} />
      </button>

      <OverlayScope overlay={isTop}>{portaled ? createPortal(menu, document.body) : menu}</OverlayScope>
    </div>
  );
}

function Group({ label, children }) {
  return (
    <div className={styles.group} role="group" aria-label={label || undefined}>
      {label && <Eyebrow as="div" role="presentation" className={styles.groupLabel}>{label}</Eyebrow>}
      {children}
    </div>
  );
}

function Row({
  active,
  disabled,
  onClick,
  leading,
  trailing,
  caption,
  children,
}) {
  const choice = active !== undefined;
  return (
    <button
      type="button"
      role={choice ? "menuitemradio" : "menuitem"}
      aria-checked={choice ? !!active : undefined}
      className={menuRowClass({ selected: active })}
      onClick={onClick}
      disabled={disabled}
    >
      {leading ? (
        <span className={styles.rowLeading}>{leading}</span>
      ) : (
        choice && <MenuCheck on={!!active} />
      )}
      <span className={styles.rowMain}>
        <span className={styles.rowName}>{children}</span>
        {caption && <span className={styles.rowCaption}>{caption}</span>}
      </span>
      {trailing && <span className={styles.rowTrailing}>{trailing}</span>}
    </button>
  );
}

function Empty({ children }) {
  return <div className={styles.emptyRow}>{children}</div>;
}

function variantClass(variant) {
  if (variant === "field" || variant === "outlined") return styles.triggerField;
  if (variant === "list") return styles.triggerList;
  return "";
}

Dropdown.Group = Group;
Dropdown.Row = Row;
Dropdown.Empty = Empty;
