import { resolve } from "node:path";
import { expect, type Page, test } from "@playwright/test";

const capture = process.env.LEDGERGUARD_PORTFOLIO_CAPTURE === "1";
const password = process.env.E2E_DEMO_PASSWORD ?? "DemoOnly!ChangeMe123456";

async function signIn(page: Page, role: "analyst" | "auditor") {
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("API online");
  await page.getByLabel("Email").fill(`${role}@ledgerguard.invalid`);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: /Welcome, Synthetic/ })).toBeVisible();
}

async function screenshot(page: Page, section: string, name: string) {
  if (!capture) return;
  await page.locator(section).screenshot({
    path: resolve("../docs/portfolio/images", `${name}.png`),
    animations: "disabled",
  });
}

test("portfolio demo follows reconciliation, a cited alert and a read-only case", async ({ page, baseURL }) => {
  if (capture) {
    expect(baseURL).toBe("http://localhost:5173");
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await signIn(page, "analyst");
  await page.getByRole("button", { name: "Run reconciliation" }).click();
  const complete = page.getByText("Background reconciliation completed.");
  await expect(async () => {
    if (await page.getByRole("button", { name: "Refresh status" }).isVisible()) {
      await page.getByRole("button", { name: "Refresh status" }).click();
    }
    await expect(complete).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 20_000 });
  await page.getByRole("button", { name: "Review", exact: true }).first().click();
  await screenshot(page, "#dashboard", "reconciliation");

  await page.getByRole("button", { name: "Evaluate synthetic account" }).click();
  await page.getByRole("button", { name: "Explain alert" }).first().click();
  await expect(page.getByText(/The evaluated transaction amount was/)).toBeVisible();
  await page.getByText("Source fields", { exact: true }).first().click();
  await expect(page.getByText("evidence.subject.amount", { exact: true })).toBeVisible();
  await screenshot(page, "#fraud-monitor", "alert-explanation");

  // Reload the case workspace after generating its source alerts.
  await signIn(page, "analyst");
  await page.getByRole("button", { name: /Create case for/ }).first().click();
  const note = "Synthetic portfolio demo: checked stored alert evidence.";
  await page.getByRole("button", { name: "Assign to me" }).click();
  await expect(page.getByText("Case assigned to you.")).toBeVisible();
  await page.getByLabel("Add investigation note").fill(note);
  await page.getByRole("button", { name: "Add comment" }).click();
  await expect(page.locator(".case-detail").getByRole("listitem").filter({ hasText: note })).toBeVisible();
  const title = await page.locator(".case-detail h3").innerText();
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, "auditor");
  await page.getByRole("button", { name: title }).click();
  await expect(page.locator(".case-detail").getByRole("listitem").filter({ hasText: note })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add comment" })).toHaveCount(0);
  await screenshot(page, ".case-detail", "auditor-case");
});
