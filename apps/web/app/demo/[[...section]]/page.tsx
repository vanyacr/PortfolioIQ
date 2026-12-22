import { notFound } from "next/navigation";
import { WorkspacePage, type WorkspacePageKey } from "@/components/workspace-page";

const PUBLIC_SECTIONS = ["overview", "portfolios", "holdings", "transactions", "imports", "quality", "analytics", "history", "reports", "settings", "help"];

export default async function DemoPage({ params }: { params: Promise<{ section?: string[] }> }) {
  const section = (await params).section || ["overview"];
  if (section.length !== 1 || !PUBLIC_SECTIONS.includes(section[0])) notFound();
  return <WorkspacePage page={section[0] as WorkspacePageKey}/>;
}
