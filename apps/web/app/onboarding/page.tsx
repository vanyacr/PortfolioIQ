"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight } from "lucide-react";
import { api, jsonRequest, type Profile } from "@/lib/data";
import { Brand } from "@/components/brand";
import { Button, ErrorNotice } from "@/components/ui";

const steps = ["Welcome to PortfolioIQ", "What brings you here?", "Create your first portfolio", "Choose your market", "Start with your data"];

export default function Onboarding() {
  const [step, setStep] = useState(0);
  const [displayName, setName] = useState("");
  const [purpose, setPurpose] = useState<Profile["purpose"]>("personal");
  const [portfolio, setPortfolio] = useState("My portfolio");
  const [error, setError] = useState<unknown>();
  const [pending, setPending] = useState(false);
  const router = useRouter();
  async function finish(path: string) {
    setPending(true); setError(undefined);
    try {
      await api("/onboarding", jsonRequest("POST", { display_name: displayName, purpose, currency: "INR", market: "India",
        portfolio: { name: portfolio, color: "sage", icon: "wallet" } }));
      router.push(path);
    } catch (error) { setError(error); }
    finally { setPending(false); }
  }
  return <main id="main" className="page-width onboarding">
    <Brand /><section className="surface">
      <p className="eyebrow">SETUP · STEP {step + 1} OF {steps.length}</p>
      <div className="onboarding-progress" aria-hidden="true"><span style={{ width: `${(step + 1) * 20}%` }} /></div>
      <h1>{steps[step]}</h1><ErrorNotice error={error} />
      {step === 0 && <label className="field">Display name<input maxLength={80} value={displayName} onChange={(event) => setName(event.target.value)} /></label>}
      {step === 1 && <label className="field">Portfolio purpose<select value={purpose} onChange={(event) => setPurpose(event.target.value as Profile["purpose"])}>
        <option value="personal">Personal investments</option><option value="family">Family investments</option><option value="multiple">Multiple investment accounts</option></select></label>}
      {step === 2 && <label className="field">Portfolio name<input maxLength={80} value={portfolio} onChange={(event) => setPortfolio(event.target.value)} /></label>}
      {step === 3 && <div className="form-grid"><label className="field">Currency<select><option>INR</option></select></label>
        <label className="field">Market<select><option>India</option></select></label></div>}
      {step === 4 && <div className="button-row">
        <Button disabled={pending} onClick={() => finish("/workspace/imports")}>Import a CSV</Button>
        <Button disabled={pending} variant="secondary" onClick={() => finish("/workspace/transactions?add=1")}>Add a transaction</Button>
        <Button disabled={pending} variant="secondary" onClick={() => finish("/demo")}>Explore demo</Button>
      </div>}
      <div className="button-row">
        {step > 0 && <Button variant="ghost" onClick={() => setStep(step - 1)}>Back</Button>}
        {step < 4 && <Button disabled={step === 0 ? !displayName.trim() : step === 2 && !portfolio.trim()} onClick={() => setStep(step + 1)}>Continue <ArrowRight size={16} /></Button>}
        {step === 1 && <Button variant="ghost" onClick={() => setStep(step + 1)}>Skip this step</Button>}
        {step === 4 && <Button disabled={pending} variant="ghost" onClick={() => finish("/workspace")}>Finish for now</Button>}
        <Link href="/support" className="text-link">Help</Link>
      </div>
    </section>
  </main>;
}
