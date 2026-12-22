import { describe, expect, it } from "vitest";
import { recoveryLifetime, recoveryProof, validRecoveryProof } from "@/lib/recovery";
import { money } from "@/lib/data";

describe("audit regressions", () => {
  it("authenticates the recovery session and enforces the server-side deadline", () => {
    const now = 1700000000000;
    const secret = "a synthetic unit-test signing secret with sufficient length";
    const proof = recoveryProof("session-one", secret, now);
    expect(validRecoveryProof("session-one", proof, secret, now)).toBe(true);
    expect(validRecoveryProof("session-two", proof, secret, now)).toBe(false);
    expect(validRecoveryProof("session-one", proof, secret, now + recoveryLifetime * 1000)).toBe(false);
    expect(validRecoveryProof("session-one", "1", secret, now)).toBe(false);
  });

  it("formats decimal strings without losing a paise at large values", () => {
    expect(money("1234567890123456.78")).toBe("₹1,23,45,67,89,01,23,456.78");
    expect(money("1.005")).toBe("₹1.01");
  });
});
