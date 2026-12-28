"use client";

import {
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ConfirmDialog, type ConfirmOptions } from "@/components/ui/ConfirmDialog";

interface OverlayContextValue {
  // drawer
  drawerExceptionId: string | null;
  drawerDirty: boolean;
  setDrawerDirty: (dirty: boolean) => void;
  openException: (id: string) => void;
  closeException: () => void;

  // confirm
  confirm: (options: ConfirmOptions) => Promise<boolean>;
  confirmValue: ConfirmOptions | null;
  dismissConfirm: () => void;

  // command palette
  paletteOpen: boolean;
  setPaletteOpen: (open: boolean) => void;

  // mobile navigation drawer
  navOpen: boolean;
  setNavOpen: (open: boolean) => void;

  // shortcuts help
  shortcutsOpen: boolean;
  setShortcutsOpen: (open: boolean) => void;
}

const OverlayContext = createContext<OverlayContextValue | null>(null);

export function useOverlay() {
  const ctx = useContext(OverlayContext);
  if (!ctx) throw new Error("useOverlay must be used within OverlayProvider");
  return ctx;
}

export function OverlayProvider({ children }: { children: ReactNode }) {
  const [drawerExceptionId, setDrawerExceptionId] = useState<string | null>(null);
  const [drawerDirty, setDrawerDirty] = useState(false);
  const [confirmValue, setConfirmValue] = useState<ConfirmOptions | null>(null);
  const confirmResolver = useRef<((v: boolean) => void) | null>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);

  const openException = useCallback((id: string) => {
    setDrawerDirty(false);
    setDrawerExceptionId(id);
  }, []);

  const closeException = useCallback(() => {
    setDrawerDirty(false);
    setDrawerExceptionId(null);
  }, []);

  const confirm = useCallback(
    (userOptions: ConfirmOptions) =>
      new Promise<boolean>((resolve) => {
        // Cancel any in-flight confirm first.
        confirmResolver.current?.(false);
        confirmResolver.current = (v) => resolve(v);
        setConfirmValue({
          ...userOptions,
          onConfirm: () => {
            userOptions.onConfirm?.();
            confirmResolver.current?.(true);
            confirmResolver.current = null;
          },
        });
      }),
    [],
  );

  const dismissConfirm = useCallback(() => {
    setConfirmValue(null);
    confirmResolver.current?.(false);
    confirmResolver.current = null;
  }, []);

  const value: OverlayContextValue = {
    drawerExceptionId,
    drawerDirty,
    setDrawerDirty,
    openException,
    closeException,
    confirm,
    confirmValue,
    dismissConfirm,
    paletteOpen,
    setPaletteOpen,
    navOpen,
    setNavOpen,
    shortcutsOpen,
    setShortcutsOpen,
  };

  return (
    <OverlayContext.Provider value={value}>
      {children}
      <ConfirmDialog options={confirmValue} onDismiss={dismissConfirm} />
    </OverlayContext.Provider>
  );
}