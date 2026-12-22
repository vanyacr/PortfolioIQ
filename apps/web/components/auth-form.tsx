"use client";

import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArrowRight } from "lucide-react";
import { googleSignIn, submitAuth } from "@/app/auth/actions";
import { Brand } from "./brand";
import { HeroPreview } from "./hero-preview";
import { Button, ErrorNotice } from "./ui";

const labels = {
  "sign-in": ["Welcome back", "Sign in to your portfolio workspace.", "Sign in"],
  "sign-up": ["Create your account", "Start with your first portfolio.", "Create account"],
  "forgot-password": ["Reset your password", "We’ll email a link to reset your password.", "Send reset link"],
  "reset-password": ["Choose a new password", "Use at least 10 characters.", "Update password"],
} as const;

export type AuthMode = keyof typeof labels;

export function AuthForm({ mode, configured, google, flash }: {
  mode: AuthMode; configured: boolean; google: boolean; flash?: string;
}) {
  const [status, setStatus] = useState<{ error?: string; message?: string }>({});
  const schema = z.object({
    email: mode === "reset-password" ? z.string() : z.email("Enter a valid email address."),
    password: mode === "forgot-password" ? z.string() : z.string()
      .min(mode === "sign-in" ? 1 : 10, mode === "sign-in" ? "Enter your password." : "Use at least 10 characters.")
      .max(128),
  });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema), defaultValues: { email: "", password: "" } });
  return <main id="main" className="auth-layout">
    <div className="auth-main">
      <Brand />
      <form className="auth-form" noValidate onSubmit={form.handleSubmit(async (values) => setStatus(await submitAuth(mode, values)))}>
        <h1>{labels[mode][0]}</h1><p className="muted">{labels[mode][1]}</p>
        {!configured && <p className="notice" role="status">Account access requires a configured Supabase project. <Link className="text-link" href="/demo">Explore the demo</Link></p>}
        <ErrorNotice error={status.error || (flash === "callback" ? "This sign-in or recovery link is invalid or expired." : undefined)} />
        {(status.message || flash === "reset") && <p className="notice" role="status">{status.message || "Password updated. Sign in with your new password."}</p>}
        {mode !== "reset-password" && <label className="field">Email address<input type="email" autoComplete="email" placeholder="you@example.com" {...form.register("email")} aria-invalid={!!form.formState.errors.email} />
          <small className="error-text">{form.formState.errors.email?.message}</small></label>}
        {mode !== "forgot-password" && <label className="field">Password<input type="password" autoComplete={mode === "sign-in" ? "current-password" : "new-password"} {...form.register("password")} aria-invalid={!!form.formState.errors.password} />
          <small className="error-text">{form.formState.errors.password?.message}</small></label>}
        <Button disabled={!configured || form.formState.isSubmitting} type="submit">{labels[mode][2]} <ArrowRight size={17} /></Button>
        <div className="auth-links">
          {mode === "sign-in" ? <><Link href="/forgot-password" className="text-link">Forgot password?</Link><Link href="/sign-up" className="text-link">Create an account</Link></> :
            <Link href="/sign-in" className="text-link">Back to sign in</Link>}
        </div>
        {mode === "sign-up" && <p className="data-note">By registering you agree to the <Link href="/terms" className="text-link">terms</Link> and can review the <Link href="/privacy" className="text-link">privacy policy</Link>.</p>}
      </form>
      {configured && google && (mode === "sign-in" || mode === "sign-up") && <form action={googleSignIn} className="mt-4">
        <Button type="submit" variant="secondary">Continue with Google</Button></form>}
    </div>
    <aside className="auth-aside"><h2>Your investments, beautifully connected.</h2>
      <p>Organize holdings, reconcile imports and see your portfolio in one place.</p><HeroPreview /></aside>
  </main>;
}
