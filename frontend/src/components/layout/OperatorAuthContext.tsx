"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";

interface OperatorAuthContextValue {
  token: string;
  authError: string | null;
  setToken: (t: string) => void;
  clearToken: (reason?: string) => void;
  setAuthError: (msg: string | null) => void;
}

const OperatorAuthContext = createContext<OperatorAuthContextValue>({
  token: "",
  authError: null,
  setToken: () => {},
  clearToken: () => {},
  setAuthError: () => {},
});

/**
 * Holds the operator's Bearer token strictly in React memory.
 * Never persists to localStorage, sessionStorage, URLs, or logs.
 */
export function OperatorAuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setTokenState] = useState<string>("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [session, setSession] = useState(0);

  const setToken = useCallback((t: string) => {
    setAuthError(null);
    setTokenState(t.trim());
  }, []);

  const clearToken = useCallback((reason?: string) => {
    setTokenState("");
    setAuthError(reason ?? null);
    // Drop cached route state, including private responses in inactive Next.js pages.
    setSession(n => n + 1);
  }, []);

  useEffect(() => {
    const lock = () => clearToken();
    window.addEventListener("pagehide", lock);
    return () => window.removeEventListener("pagehide", lock);
  }, [clearToken]);

  return (
    <OperatorAuthContext.Provider key={session} value={{ token, authError, setToken, clearToken, setAuthError }}>
      {children}
    </OperatorAuthContext.Provider>
  );
}

export function useOperatorAuth() {
  return useContext(OperatorAuthContext);
}
