import { vi } from "vitest";

// react-native imports resolve to a tiny shim so libs that pull `import {Platform} from 'react-native'` don't blow up under jsdom. The hook tests we run here don't render RN components — they exercise pure JS state machines.
vi.mock("react-native", () => ({
  Platform: { OS: "ios", select: (sel) => sel?.ios ?? sel?.default },
  AppState: { addEventListener: () => ({ remove: () => {} }), currentState: "active" },
  Linking: { openURL: vi.fn(async () => true) },
  Keyboard: { addListener: () => ({ remove: () => {} }), dismiss: () => {} },
  Dimensions: { get: () => ({ height: 852, width: 393 }), addEventListener: () => ({ remove: () => {} }) },
}));

// react-native-svg ships untranspiled — importing Icon is a parse error without this
vi.mock("react-native-svg", async () => {
  const React = await import("react");
  const el = (tag) => ({ children, ...props }) => React.createElement(tag, props, children);
  return {
    default: el("svg"),
    Svg: el("svg"),
    Circle: el("circle"),
    Defs: el("defs"),
    G: el("g"),
    Line: el("line"),
    LinearGradient: el("linearGradient"),
    Path: el("path"),
    Polygon: el("polygon"),
    Polyline: el("polyline"),
    Rect: el("rect"),
    Stop: el("stop"),
    Text: el("text"),
  };
});

vi.mock("expo-router", () => ({
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn(), canGoBack: () => false }),
  usePathname: () => "/",
  useLocalSearchParams: () => ({}),
  useFocusEffect: (fn) => { fn?.(); },
  useNavigation: () => ({ setOptions: vi.fn(), addListener: () => () => {}, dispatch: vi.fn() }),
}));

vi.mock("react-native-reanimated", () => import("./tests/mocks/reanimated.js"));
vi.mock("expo-audio", () => ({
  AudioModule: { requestRecordingPermissionsAsync: async () => ({ granted: true }) },
  RecordingPresets: { HIGH_QUALITY: {} },
  setAudioModeAsync: async () => {},
  useAudioRecorder: () => ({ prepareToRecordAsync: async () => {}, record: () => {}, stop: async () => {}, uri: "file:///rec.m4a" }),
  useAudioRecorderState: () => ({ durationMillis: 0, metering: -160 }),
  createAudioPlayer: () => ({ play: () => {}, pause: () => {}, remove: () => {}, addListener: () => ({ remove: () => {} }) }),
}));
vi.mock("react-native-gesture-handler/ReanimatedSwipeable", async () => {
  const React = await import("react");
  const Swipeable = React.forwardRef(({ children, renderRightActions }, ref) => {
    React.useImperativeHandle(ref, () => ({ close: () => {}, openRight: () => {}, reset: () => {} }));
    return React.createElement("div", { "data-swipeable": "" }, children, renderRightActions ? React.createElement("div", { "data-swipe-actions": "" }, renderRightActions()) : null);
  });
  return { default: Swipeable };
});
vi.mock("react-native-worklets", () => ({ scheduleOnRN: (fn, ...args) => fn(...args) }));
vi.mock("react-native-screens", async () => {
  const React = await import("react");
  return { FullWindowOverlay: ({ children }) => React.createElement("div", { "data-testid": "full-window-overlay" }, children) };
});
vi.mock("react-native-gesture-handler", () => {
  const gesture = () => new Proxy({}, { get: (target, key) => (key in target ? target[key] : () => gesture()) });
  return { Gesture: { Pan: gesture, Tap: gesture, Simultaneous: gesture, Exclusive: gesture }, GestureDetector: ({ children }) => children, GestureHandlerRootView: ({ children }) => children };
});
vi.mock("./src/components/Pressable.jsx", async () => {
  const RN = await import("react-native");
  const React = await import("react");
  let Pressable;
  try {
    Pressable = RN.Pressable;
  } catch {
    Pressable = ({ children, style, onPress, ...p }) => React.createElement("div", { ...p, onClick: onPress }, typeof children === "function" ? children({ pressed: false }) : children);
  }
  const still = { style: {}, pressIn: () => {}, pressOut: () => {} };
  return { Pressable, useSquash: () => still, usePressMotion: () => ({ progress: { value: 0 }, pressIn: () => {}, pressOut: () => {} }) };
});

vi.mock("expo-secure-store", () => ({
  getItemAsync: vi.fn(async () => null),
  setItemAsync: vi.fn(async () => {}),
  deleteItemAsync: vi.fn(async () => {}),
}));
