import type { Metadata } from "next";
import { WorkspaceProvider } from "@/components/workspace-context";
import { WorkspaceShell } from "@/components/shell";

export const metadata: Metadata = { title: "Synthetic demo", description: "Explore a synthetic PortfolioIQ workspace." };

export default function DemoLayout({ children }: { children: React.ReactNode }) {
  return <WorkspaceProvider demo><WorkspaceShell displayName="Demo workspace">{children}</WorkspaceShell></WorkspaceProvider>;
}
