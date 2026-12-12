"use client";

import { useCallback, useSyncExternalStore } from "react";

const listeners = new Set<() => void>();

function subscribe(cb: () => void) {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}

/** Tiny boolean preference stored in localStorage (UI-only state such as sidebar collapse). */
export function useLocalStorageFlag(key: string, fallback = false): [boolean, (v: boolean) => void] {
  const value = useSyncExternalStore(
    subscribe,
    () => {
      const raw = window.localStorage.getItem(key);
      return raw === null ? fallback : raw === "1";
    },
    () => fallback,
  );
  const set = useCallback(
    (v: boolean) => {
      window.localStorage.setItem(key, v ? "1" : "0");
      listeners.forEach((l) => l());
    },
    [key],
  );
  return [value, set];
}
