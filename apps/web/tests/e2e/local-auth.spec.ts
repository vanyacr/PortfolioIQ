import { expect as baseExpect, test, type APIRequestContext } from "@playwright/test";
import { randomUUID } from "node:crypto";

const mailpit = process.env.PLAYWRIGHT_SUPABASE_MAILPIT_URL;
const supabase = process.env.PLAYWRIGHT_LOCAL_SUPABASE_URL;
const loopback = (value: string | undefined) => !!value && ["localhost", "127.0.0.1"].includes(new URL(value).hostname);
const enabled = process.env.PLAYWRIGHT_ENABLE_ACCOUNT_DELETION === "1" && loopback(mailpit) &&
  loopback(supabase) && loopback(process.env.PLAYWRIGHT_BASE_URL || "http://localhost:3000");
const expect = baseExpect.configure({ timeout: 15000 });

async function mailLink(request: APIRequestContext, recipient: string, subject: RegExp) {
  let id = "";
  await expect.poll(async () => {
    const response = await request.get(`${mailpit}/api/v1/messages`);
    const inbox: { messages: { ID: string; Subject: string; To: { Address: string }[] }[] } = await response.json();
    id = inbox.messages.find((item) => subject.test(item.Subject) &&
      item.To.some((address) => address.Address === recipient))?.ID || "";
    return id;
  }, { timeout: 30000 }).not.toBe("");
  const message = await (await request.get(`${mailpit}/api/v1/message/${id}`)).json() as { HTML: string };
  const link = message.HTML.match(/href="([^"]+(?:verify|token_hash)[^"]*)"/)?.[1]?.replaceAll("&amp;", "&");
  expect(link).toBeDefined();
  expect(loopback(link)).toBe(true);
  return link!;
}

test("local Supabase sign-up, login, recovery and reauthenticated deletion", async ({ page, request }) => {
  test.skip(!enabled, "Requires an isolated loopback Supabase Auth and Mailpit stack and explicit test deletion opt-in.");
  test.setTimeout(150000);
  const email = `portfolioiq-${randomUUID()}@example.com`;
  const password = "Example-only-9!password";
  const newPassword = "New-example-only-4!password";
  await page.goto("/sign-up");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText(/Check your email for a link/)).toBeVisible();
  await page.goto(await mailLink(request, email, /confirm/i));
  await expect(page.getByRole("heading", { name: "Welcome to PortfolioIQ" })).toBeVisible();
  await page.getByLabel("Display name").fill("Isolated test user");
  for (let step = 0; step < 4; step++) await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Finish for now" }).click();
  await expect(page).toHaveURL(/\/workspace/, { timeout: 15000 });
  const foreign = await page.request.post("/api/data/profile", {
    headers: { Origin: "https://unrelated.example" }, data: { display_name: "Untrusted origin" },
  });
  expect(foreign.status()).toBe(403);
  await page.goto("/workspace/imports");
  await page.getByLabel("Drop CSVs or choose files").setInputFiles({
    name: "synthetic-indian.csv", mimeType: "text/csv", buffer: Buffer.from(
      '"owner","ticker","company","sector","side","qty","price","fees","currency","date"\n' +
      'Audit,TCS,TCS,Technology,BUY,1.5,"1,23,456.78",2.50,INR,02-01-2025\n',
    ),
  });
  await page.getByRole("combobox", { name: "Date format" }).selectOption("%d-%m-%Y");
  await page.getByRole("combobox", { name: "Number format" }).selectOption("indian");
  await page.getByRole("button", { name: "Validate and preview" }).click();
  await expect(page.getByText("1 accepted · 0 rejected · 0 duplicates")).toBeVisible();
  const pending = await page.request.get("/api/data/transactions?search=TCS");
  expect((await pending.json()).rows).toHaveLength(0);
  await page.getByRole("button", { name: "Confirm import" }).click();
  await expect(page.getByRole("heading", { name: "Import complete" })).toBeVisible();
  await page.goto("/workspace/holdings");
  await expect(page.getByText("Unavailable", { exact: true }).first()).toBeVisible();
  await page.goto("/workspace/settings");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/sign-in/);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/workspace/);
  await page.goto("/reset-password");
  await page.getByLabel("Password", { exact: true }).fill("Rejected-without-a-link-99!");
  await page.getByRole("button", { name: "Update password" }).click();
  await expect(page.getByText("Open a current password reset link first.")).toBeVisible();
  await page.goto("/workspace/settings");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/sign-in/);
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(page.getByRole("heading", { name: "Reset your password" })).toBeVisible({ timeout: 15000 });
  await page.getByLabel("Email address").fill(email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText(/check your email for a password reset link/i)).toBeVisible();
  const recovery = await mailLink(request, email, /reset/i);
  await page.goto(recovery);
  await expect(page.getByRole("heading", { name: "Choose a new password" })).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill(newPassword);
  await page.getByRole("button", { name: "Update password" }).click();
  await expect(page.getByText("Password updated. Sign in with your new password.")).toBeVisible();
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByText("Sign-in failed. Check your email and password.")).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill(newPassword);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/workspace/);
  await page.goto("/workspace/settings");
  await page.getByRole("button", { name: "Delete account", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Current password").fill(password);
  await dialog.getByLabel("Type DELETE to confirm").fill("DELETE");
  await dialog.getByRole("button", { name: "Delete my account" }).click();
  await expect(dialog.getByRole("alert")).toContainText("Password verification failed.");
  await dialog.getByLabel("Current password").fill(newPassword);
  await dialog.getByRole("button", { name: "Delete my account" }).click();
  await expect(page).toHaveURL(/\/sign-in/);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(newPassword);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByText("Sign-in failed. Check your email and password.")).toBeVisible();
  await page.goto("/workspace");
  await expect(page).toHaveURL(/\/sign-in/);
});
