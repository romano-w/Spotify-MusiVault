import { test, expect } from "@playwright/test";

test("connect, sync, browse, compare, back up, and restore through the real API", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("https://**/*", (route) => route.abort());
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "A home for your music." }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Connect Spotify", exact: true })
    .click();
  await expect(page.getByText("Test listener", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Sync now", exact: true }).click();
  await expect(
    page.getByText("succeeded", { exact: true }).first(),
  ).toBeVisible({ timeout: 20000 });
  await page.screenshot({ path: "test-results/overview.png", fullPage: true });
  await page.getByRole("button", { name: "Library", exact: true }).click();
  await expect(page.getByText("Test song", { exact: true })).toBeVisible();
  await page
    .getByRole("textbox", { name: "Search collection" })
    .fill("missing");
  await expect(page.getByText("No matches found")).toBeVisible();
  // Search also matches artist names, and the open tab survives a reload.
  await page
    .getByRole("textbox", { name: "Search collection" })
    .fill("test artist");
  await expect(page.getByText("Test song", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Library" })).toBeVisible();
  await expect(page).toHaveURL(/#\/library$/);
  await page.getByRole("textbox", { name: "Search collection" }).fill("");
  await page.getByRole("button", { name: "Playlists", exact: true }).click();
  await page
    .getByRole("button", { name: "Test playlist", exact: true })
    .click();
  await expect(page.getByText("Test song", { exact: true })).toHaveCount(2);
  await page.getByRole("button", { name: "Statistics", exact: true }).click();
  await expect(page.getByText("Test song", { exact: true })).toBeVisible();
  // Trends: charts render and a chart mark opens the songs behind it.
  await page.getByRole("button", { name: "Trends", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Your library over time" }),
  ).toBeVisible();
  await page.getByRole("button", { name: /your busiest month/ }).click();
  const drawer = page.getByRole("dialog");
  await expect(drawer.getByText("Test song", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).toHaveCount(0);
  await page.getByRole("button", { name: /^Backups/ }).click();
  await page
    .getByRole("button", { name: "Back up local data", exact: true })
    .click();
  await expect(page.locator(".snapshot")).toHaveCount(2, { timeout: 15000 });
  await page.getByRole("button", { name: "Statistics", exact: true }).click();
  await page.getByLabel("Earlier snapshot").selectOption({ index: 2 });
  await page.getByLabel("Later snapshot").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Compare snapshots" }).click();
  await expect(page.getByText("Playlists added: None")).toBeVisible();
  await page.getByRole("button", { name: "Recovery", exact: true }).click();
  await page
    .getByLabel("1. Choose a verified snapshot")
    .selectOption({ index: 1 });
  await page.getByLabel(/Test playlist/).check();
  await page.getByRole("button", { name: "Preview recovery" }).click();
  await expect(page.getByText("2 restorable items · 0 skipped")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Create new playlists" }),
  ).toBeDisabled();
  await page
    .getByLabel("I confirm creation of these new playlists in Spotify.")
    .check();
  await page.screenshot({ path: "test-results/recovery.png", fullPage: true });
  await page.getByRole("button", { name: "Create new playlists" }).click();
  await expect(page.getByText(/Recovery started/)).toBeVisible();
  await page.getByRole("button", { name: /^Backups/ }).click();
  await expect(page.getByText(/Test playlist: complete/)).toBeVisible({
    timeout: 15000,
  });
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await page.getByRole("button", { name: "Disconnect", exact: true }).click();
  await page.getByRole("button", { name: "Library", exact: true }).click();
  await expect(page.getByText("Test song", { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "test-results/mobile.png", fullPage: true });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  expect(errors).toEqual([]);
});

test("server failure offers a visible error and preserves the page", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "A home for your music." }),
  ).toBeVisible();
  await page.route("**/api/status", (route) => route.abort());
  await page.getByRole("button", { name: "Refresh dashboard" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Cannot reach the local server",
  );
});

test("a shared Client ID can be saved from Settings", async ({ page }) => {
  await page.goto("/#/settings");
  await page.getByText("Change Client ID").click();
  const field = page.getByLabel("Spotify Client ID");
  await field.fill("not-a-client-id");
  await page.getByRole("button", { name: "Save Client ID" }).click();
  await expect(page.getByRole("alert")).toContainText("32 letters and numbers");
  await field.fill("0123456789abcdef0123456789abcdef");
  await page.getByRole("button", { name: "Save Client ID" }).click();
  await expect(
    page.getByText("Client ID saved. Connect Spotify next."),
  ).toBeVisible();
});
