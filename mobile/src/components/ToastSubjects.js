import { createContext, useContext, useEffect } from 'react';

export const ToastSubjectsContext = createContext(null);

export function useToastSubjects(resolve) {
  const resolver = useContext(ToastSubjectsContext);
  useEffect(() => {
    if (!resolver || !resolve) return undefined;
    return resolver.add(resolve);
  }, [resolver, resolve]);
}
