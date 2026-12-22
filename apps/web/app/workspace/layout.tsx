import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { WorkspaceProvider } from "@/components/workspace-context";
import { WorkspaceShell } from "@/components/shell";
import { ScopedQueries } from "@/components/providers";
import { apiOrigin, supabaseServer } from "@/lib/supabase";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Workspace", robots: { index: false, follow: false } };

export default async function PrivateLayout({ children }: { children: React.ReactNode }) {
  const supabase = await supabaseServer();
  if (!supabase) redirect("/sign-in?error=setup");
  const verified = await supabase.auth.getClaims();
  if (verified.error || !verified.data?.claims.sub) redirect("/sign-in");
  const session = (await supabase.auth.getSession()).data.session;
  if (!session) redirect("/sign-in");
  let profile: { display_name: string } | null = null;
  let unavailable = false;
  try {
    const response = await fetch(`${apiOrigin()}/profile`, {
      headers: { Authorization: `Bearer ${session.access_token}` }, cache: "no-store",
    });
    if (response.ok) profile = await response.json();
    else unavailable = true;
  } catch { unavailable = true; }
  if (!profile && !unavailable) redirect("/onboarding");
  return <ScopedQueries key={String(verified.data.claims.sub)}>
    <WorkspaceProvider demo={false}><WorkspaceShell displayName={profile?.display_name || "My account"}>
      {children}</WorkspaceShell></WorkspaceProvider>
  </ScopedQueries>;
}
