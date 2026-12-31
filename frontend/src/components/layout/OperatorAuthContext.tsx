"use client";

import React, { createContext, useContext, useState } from "react";

interface OperatorAuthContextValue {
  token: string;
  setToken: (t: string) => void;
  clearToken: () => void;
}

const OperatorAuthContext = createContext<OperatorAuthContextValue>({
  token: "",
  setToken: () => {},
  clearToken: () => {},
});

/**
 * Holds the operator's Bearer token strictly in React memory.
 * Never persists to localStorage, sessionStorage, URLs, or logs.
 */
export function OperatorAuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setTokenState] = useState<string>("");

  const setToken = (t: string) => setTokenState(t.trim());
  const clearToken = () => setTokenState("");

  return (
    <OperatorAuthContext.Provider value={{ token, setToken, clearToken }}>
      {children}
    </OperatorAuthContext.Provider>
  );
}

export function useOperatorAuth() {
  return useContext(OperatorAuthContext);
}
