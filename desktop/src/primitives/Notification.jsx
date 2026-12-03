import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import { WORKGROUP_SHAPE } from "../../../common/shapes.mjs";
import { TOAST, addToast, leadState, pileHeight, pileLayout, pileOrder, toastLabel, toastSpec } from "../../../common/toastSpec.mjs";
import { EXIT_FALLBACK_MS } from "../hooks/useExit.js";
import Fold from "./Fold.jsx";
import Icon from "./Icon.jsx";
import styles from "./Notification.module.css";

const NotifyContext = createContext(null);
const SubjectsContext = createContext(null);
const NOOP_NOTIFY = () => null;

export function NotificationProvider({ children }) {
  const [items, setItems] = useState([]);
  const itemsRef = useRef(items);
  const seq = useRef(0);
  const resolver = useRef(null);

  const commit = useCallback((next) => {
    itemsRef.current = next;
    setItems(next);
  }, []);

  const removals = useRef(new Map());

  const remove = useCallback((key) => {
    clearTimeout(removals.current.get(key));
    removals.current.delete(key);
    if (!itemsRef.current.some((x) => x.key === key && x.leaving)) return;
    commit(itemsRef.current.filter((x) => x.key !== key));
  }, [commit]);

  const leave = useCallback((key) => {
    if (!itemsRef.current.some((x) => x.key === key)) return;
    commit(itemsRef.current.map((x) => (x.key === key ? { ...x, leaving: true } : x)));
    clearTimeout(removals.current.get(key));
    removals.current.set(key, setTimeout(() => remove(key), EXIT_FALLBACK_MS));
  }, [commit, remove]);

  useEffect(() => () => {
    for (const t of removals.current.values()) clearTimeout(t);
  }, []);

  const [said, setSaid] = useState({ polite: ["", 0], assertive: ["", 0] });

  const notify = useCallback((input) => {
    const spec = toastSpec(input);
    if (!spec.title) return null;
    seq.current += 1;
    const { items: next, key, announce } = addToast(itemsRef.current, spec, { now: Date.now(), seq: seq.current });
    clearTimeout(removals.current.get(key));
    removals.current.delete(key);
    commit(next);
    if (announce) {
      const line = toastLabel({ ...spec, count: 1 });
      setSaid((prev) => { const lane = spec.kind === "danger" ? "assertive" : "polite"; return { ...prev, [lane]: [line, prev[lane][1] + 1] }; });
    }
    return key;
  }, [commit]);

  useEffect(() => {
    window.notify = notify;
    window.notifyClear = leave;
    return () => {
      if (window.notify === notify) delete window.notify;
      if (window.notifyClear === leave) delete window.notifyClear;
    };
  }, [notify, leave]);

  return (
    <SubjectsContext.Provider value={resolver}>
      <NotifyContext.Provider value={notify}>
        {children}
        <span aria-live="polite" style={UNSEEN}><span key={said.polite[1]}>{said.polite[0]}</span></span>
        <span aria-live="assertive" style={UNSEEN}><span key={said.assertive[1]}>{said.assertive[0]}</span></span>
        <NotificationPile items={items} resolver={resolver} onLeave={leave} onRemove={remove} />
      </NotifyContext.Provider>
    </SubjectsContext.Provider>
  );
}

export function useNotify() {
  return useContext(NotifyContext) ?? NOOP_NOTIFY;
}

export function useToastSubjects(resolve) {
  const resolver = useContext(SubjectsContext);
  useEffect(() => {
    if (!resolver) return undefined;
    resolver.current = resolve;
    return () => {
      if (resolver.current === resolve) resolver.current = null;
    };
  }, [resolver, resolve]);
}

const nominal = (item) => (item.hint ? TOAST.hintH : TOAST.lineH);
const UNSEEN = { position: "absolute", width: 1, height: 1, overflow: "hidden", clipPath: "inset(50%)", whiteSpace: "nowrap" };
const keyboardFocus = () => document.documentElement.dataset.modality !== "pointer";

function NotificationPile({ items, resolver, onLeave, onRemove }) {
  const order = pileOrder(items);
  const [hover, setHover] = useState(false);
  const [focus, setFocus] = useState(false);
  const [near, setNear] = useState(null);
  const [heights, setHeights] = useState({});
  const nodes = useRef(new Map());
  const pileRef = useRef(null);
  const fanned = (hover || focus) && order.length > 0;
  const keys = order.map((item) => item.key).join("|");

  useEffect(() => {
    if (focus && !pileRef.current?.contains(document.activeElement)) setFocus(false);
  });

  useEffect(() => {
    if (near && !order.some((item) => item.key === near)) setNear(null);
  }, [keys]);

  useLayoutEffect(() => {
    const next = {};
    let changed = false;
    for (const item of order) {
      const node = nodes.current.get(item.key);
      const h = node?.offsetHeight || nominal(item);
      next[item.key] = h;
      if (heights[item.key] !== h) changed = true;
    }
    if (changed || Object.keys(heights).length !== order.length) setHeights(next);
  });

  useEffect(() => {
    if (order.length === 0) {
      setHover(false);
      setFocus(false);
    }
  }, [order.length]);

  const sizes = order.map((item) => heights[item.key] ?? nominal(item));
  const layout = pileLayout(sizes, fanned);

  return (
    <div
      ref={pileRef}
      className={styles.pile}
      data-fanned={fanned || undefined}
      role="region"
      aria-label="Notifications"
      style={{ height: pileHeight(sizes, fanned) }}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      onFocus={() => {
        if (keyboardFocus()) setFocus(true);
      }}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setFocus(false);
      }}
    >
      {order.map((item, depth) => (
        <div
          key={item.key}
          className={styles.slot}
          style={{
            transform: `translateY(${layout[depth].y}px) scale(${layout[depth].scale})`,
            zIndex: order.length - depth,
          }}
        >
          <Toast
            item={item}
            clip={layout[depth].clip}
            paused={fanned}
            open={fanned && near === item.key}
            onNear={setNear}
            resolver={resolver}
            nodeRef={(node) => {
              if (node) nodes.current.set(item.key, node);
              else nodes.current.delete(item.key);
            }}
            onLeave={onLeave}
            onRemove={onRemove}
          />
        </div>
      ))}
    </div>
  );
}

function Lead({ item, resolver }) {
  const subject = item.subject;
  if (subject) {
    const found = !subject.shape || !subject.accent ? resolver.current?.(subject) : null;
    const shape = subject.kind === "workgroup" ? WORKGROUP_SHAPE : subject.shape ?? found?.shape;
    const accent = subject.accent ?? found?.accent ?? undefined;
    return (
      <span className={styles.lead} data-lead="mark">
        <Fold shape={shape} color={accent} size={TOAST.lead} state={leadState(item.kind)} seed={subject.name} still />
      </span>
    );
  }
  return (
    <span className={styles.lead} data-lead="dot">
      <span className={`${styles.dot} ${item.kind !== "info" ? styles.dotPulse : ""}`} data-kind={item.kind} />
    </span>
  );
}

function Toast({ item, clip, paused, open, onNear, resolver, nodeRef, onLeave, onRemove }) {
  const timer = useRef(null);
  const latest = useRef(item);
  latest.current = item;
  const held = useRef(false);

  useEffect(() => {
    if (item.leaving || item.persistent || paused) return undefined;
    timer.current = setTimeout(() => onLeave(item.key), item.duration);
    return () => clearTimeout(timer.current);
  }, [item.leaving, item.persistent, item.duration, item.key, item.rev, paused, onLeave]);

  useEffect(() => {
    if (paused && !held.current) {
      held.current = true;
      latest.current.onPause?.();
    } else if (!paused && held.current) {
      held.current = false;
      latest.current.onResume?.();
    }
  }, [paused]);

  useEffect(() => {
    if (item.rev > 0 && held.current) latest.current.onPause?.();
  }, [item.rev]);

  useEffect(() => () => {
    if (held.current) latest.current.onResume?.();
  }, []);

  const label = toastLabel({ ...item, count: 1 });

  return (
    <div
      ref={nodeRef}
      role="group"
      tabIndex={0}
      aria-label={label}
      title={label}
      data-kind={item.kind}
      data-open={open || undefined}
      data-hint={item.hint ? true : undefined}
      className={`lift ${styles.toast}`}
      inert={item.leaving || undefined}
      onMouseEnter={() => onNear(item.key)}
      onMouseLeave={() => onNear((current) => (current === item.key ? null : current))}
      onFocus={() => onNear(item.key)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) onNear((current) => (current === item.key ? null : current));
      }}
      onAnimationEnd={(event) => {
        if (item.leaving && event.target === event.currentTarget && event.animationName.includes("notif-out")) onRemove(item.key);
      }}
      style={{
        ...(clip ? { height: clip, minHeight: 0, overflow: "hidden" } : null),
        animation: item.leaving
          ? "ds-notif-out var(--dur-spring-exit) var(--spring-exit) both, ds-lift-out var(--dur-spring-exit) var(--spring-exit) both"
          : "ds-notif-in var(--dur-surface) var(--spring-surface) both, ds-lift-in var(--dur-surface) var(--spring-surface) both",
      }}
    >
      <Lead item={item} resolver={resolver} />
      <span className={styles.body}>
        <span className={styles.title}>
          {item.title}
          {item.count > 1 ? <span className={styles.count} aria-hidden> ×{item.count}</span> : null}
        </span>
        {item.hint ? <span className={styles.hint}>{item.hint}</span> : null}
      </span>
      {item.action ? (
        <button
          type="button"
          className={styles.actionBtn}
          onClick={() => {
            item.onAction?.();
            onLeave(item.key);
          }}
        >
          {item.action}
        </button>
      ) : null}
      {item.persistent ? (
        <button type="button" aria-label="Dismiss" className={styles.closeBtn} onClick={() => onLeave(item.key)}>
          <Icon name="x" size={14} />
        </button>
      ) : null}
    </div>
  );
}
