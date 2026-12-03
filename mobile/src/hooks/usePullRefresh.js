import { useCallback, useEffect, useRef, useState } from 'react';

import { useToast } from '../components/Toast';
import { toastFailed } from '../../../common/toastSpec.mjs';

export function usePullRefresh(refresh) {
  const toast = useToast();
  const [refreshing, setRefreshing] = useState(false);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await refresh?.();
    } catch (e) {
      toast(toastFailed('Couldn’t refresh', e?.message ?? e));
    } finally {
      if (alive.current) setRefreshing(false);
    }
  }, [refresh]);
  return { refreshing, onRefresh };
}
