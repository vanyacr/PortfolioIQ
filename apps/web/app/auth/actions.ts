"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { z } from "zod";
import { siteOrigin, supabaseServer } from "@/lib/supabase";
import { recoveryCookie, validRecoveryProof } from "@/lib/recovery";

const emailSchema = z.email().max(254);
const passwordSchema = z.string().min(10).max(128);

export async function submitAuth(mode: string, values: { email?: string; password?: string }) {
  const supabase = await supabaseServer();
  if (!supabase) return { error: "Set the Supabase URL and publishable key to enable real authentication." };
  if (!["sign-in", "sign-up", "forgot-password", "reset-password"].includes(mode)) return { error: "Unknown action." };
  const email = emailSchema.safeParse(values.email);
  if (mode !== "reset-password" && !email.success) return { error: "Enter a valid email address." };
  if (mode === "forgot-password" && email.success) {
    const { error } = await supabase.auth.resetPasswordForEmail(email.data, {
      redirectTo: `${siteOrigin()}/auth/callback?next=/reset-password`,
    });
    if (error?.status === 429) return { error: "Please wait before requesting another link." };
    return { message: "If an account exists for that address, check your email for a password reset link." };
  }
  if (mode === "sign-in" && email.success) {
    if (!values.password || values.password.length > 128) return { error: "Enter your password." };
    const { error } = await supabase.auth.signInWithPassword({ email: email.data, password: values.password });
    if (error) return { error: error.code === "email_not_confirmed" ? "Verify your email before signing in." : "Sign-in failed. Check your email and password." };
    redirect("/workspace");
  }
  const password = passwordSchema.safeParse(values.password);
  if (!password.success) return { error: "Use a password between 10 and 128 characters." };
  if (mode === "sign-up" && email.success) {
    const { data, error } = await supabase.auth.signUp({
      email: email.data, password: password.data, options: { emailRedirectTo: `${siteOrigin()}/auth/callback?next=/onboarding` },
    });
    if (error) {
      console.warn("Supabase signup failed", { code: error.code, status: error.status, type: error.name });
      return { error: "Registration could not be completed. Try another password or request a reset." };
    }
    if (data.session) redirect("/onboarding");
    return { message: "Check your email for a link to verify your account and finish registration." };
  }
  if (mode === "reset-password") {
    const jar = await cookies();
    const claims = await supabase.auth.getClaims();
    const { data } = await supabase.auth.getSession();
    if (claims.error || !data.session ||
        !validRecoveryProof(data.session.access_token, jar.get(recoveryCookie)?.value)) {
      return { error: "Open a current password reset link first." };
    }
    const { error } = await supabase.auth.updateUser({ password: password.data });
    if (error) return { error: "The password could not be updated. Request a new link and try again." };
    jar.delete(recoveryCookie);
    await supabase.auth.signOut();
    redirect("/sign-in?notice=reset");
  }
  return { error: "Check the information and try again." };
}

export async function signOut() {
  const supabase = await supabaseServer();
  (await cookies()).delete(recoveryCookie);
  await supabase?.auth.signOut();
  redirect("/sign-in");
}

export async function googleSignIn() {
  const supabase = await supabaseServer();
  if (!supabase || process.env.NEXT_PUBLIC_GOOGLE_OAUTH !== "true") redirect("/sign-in?error=setup");
  const { data, error } = await supabase.auth.signInWithOAuth({
    provider: "google", options: { redirectTo: `${siteOrigin()}/auth/callback?next=/workspace` },
  });
  if (error || !data.url) redirect("/sign-in?error=callback");
  redirect(data.url);
}
