import { createHmac, timingSafeEqual } from "node:crypto";

export const recoveryCookie = "portfolioiq_recovery";
export const recoveryLifetime = 600;

function signature(token: string, expires: string, secret: string) {
  return createHmac("sha256", secret).update(`portfolioiq:password-recovery\0${expires}\0`).update(token).digest("hex");
}

export function recoveryProof(token: string, secret = process.env.RECOVERY_COOKIE_SECRET, now = Date.now()) {
  if (!secret || secret.length < 32) return undefined;
  const expires = String(Math.floor(now / 1000) + recoveryLifetime);
  return `${expires}.${signature(token, expires, secret)}`;
}

export function validRecoveryProof(token: string, proof: string | undefined,
  secret = process.env.RECOVERY_COOKIE_SECRET, now = Date.now()) {
  const parts = proof?.match(/^([0-9]{1,12})\.([a-f0-9]{64})$/);
  if (!parts || !secret || secret.length < 32 || Number(parts[1]) <= Math.floor(now / 1000)) return false;
  return timingSafeEqual(Buffer.from(parts[2], "hex"), Buffer.from(signature(token, parts[1], secret), "hex"));
}
