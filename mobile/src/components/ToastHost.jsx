import { createContext, useContext, useEffect, useState, useSyncExternalStore } from 'react';
import { GestureHandlerRootView } from 'react-native-gesture-handler';

export const PileContext = createContext(null);

let hosts = [];
const hostListeners = new Set();
const subscribeHosts = (fn) => {
  hostListeners.add(fn);
  return () => hostListeners.delete(fn);
};
const hostSnapshot = () => hosts;
const setHosts = (next) => {
  hosts = next;
  for (const fn of hostListeners) fn();
};
export const useHosts = () => useSyncExternalStore(subscribeHosts, hostSnapshot, hostSnapshot);

export function _resetToastHostsForTests() {
  setHosts([]);
}

// The provider hands the pile here only on Android: each RN Modal is its own window there, and a Modal of our own would swallow every touch.
export function ToastHost() {
  const pile = useContext(PileContext);
  const [token] = useState(() => ({}));
  useEffect(() => {
    setHosts([...hosts, token]);
    return () => setHosts(hosts.filter((t) => t !== token));
  }, [token]);
  const list = useHosts();
  if (!pile || list[list.length - 1] !== token) return null;
  return <GestureHandlerRootView testID="toast-host" pointerEvents="box-none" style={{ position: 'absolute', top: 0, left: 0, right: 0, bottom: 0 }}>{pile}</GestureHandlerRootView>;
}

