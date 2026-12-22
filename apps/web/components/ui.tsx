"use client";

import type { ButtonHTMLAttributes, ReactNode } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Slot } from "@radix-ui/react-slot";
import { X } from "lucide-react";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...classes: (string | false | undefined)[]) { return twMerge(clsx(classes)); }

export function Button({ asChild, variant = "primary", className, ...props }: ButtonHTMLAttributes<HTMLButtonElement>
  & { asChild?: boolean; variant?: "primary" | "secondary" | "ghost" | "danger" }) {
  const Component = asChild ? Slot : "button";
  return <Component className={cn("button", `button-${variant}`, className)} {...props} />;
}

export function Modal({ open, onOpenChange, title, description, children }: {
  open: boolean; onOpenChange: (open: boolean) => void; title: string; description: string; children: ReactNode;
}) {
  return <Dialog.Root open={open} onOpenChange={onOpenChange}>
    <Dialog.Portal>
      <Dialog.Overlay className="dialog-overlay" />
      <Dialog.Content className="dialog-panel">
        <Dialog.Title>{title}</Dialog.Title>
        <Dialog.Description className="muted">{description}</Dialog.Description>
        <Dialog.Close className="icon-button dialog-close" aria-label="Close dialog"><X size={19} /></Dialog.Close>
        {children}
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>;
}

export function Empty({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return <div className="empty-state"><h3>{title}</h3><p>{children}</p>{action}</div>;
}

export function Skeleton() {
  return <div className="skeleton-layout" aria-label="Loading portfolio data" role="status">
    <span /><span /><span /><span /><span /><span />
  </div>;
}

export function ErrorNotice({ error }: { error?: unknown }) {
  const message = error instanceof Error ? error.message : typeof error === "string" ? error : "";
  return message && <p className="notice error" role="alert">{message}</p>;
}

export function TableRegion({ children, label }: { children: ReactNode; label: string }) {
  return <div className="data-scroll" tabIndex={0} role="region" aria-label={label}>{children}</div>;
}
