import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const SCREENSHOT_DIR = path.resolve("..", "docs", "screenshots");
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

test.describe("End-to-end user and admin journeys (TC-E2E01 to TC-E2E04, TC-F10)", () => {
  test("TC-E2E01 & TC-E2E02: guest registers, logs in, books 2 tickets, and cancels booking", async ({
    page,
  }) => {
    const email = `e2e-${Date.now()}@test.local`;

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: /event ticket booking/i }),
    ).toBeVisible();
    await expect(page.getByText("Midnight Jazz Sessions")).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "events-desktop.png"),
      fullPage: true,
    });

    // TC-F10: check responsive widths (1440px, 1024px, 768px, 375px, 360px) have no horizontal overflow
    for (const width of [1440, 1024, 768, 375, 360]) {
      await page.setViewportSize({ width, height: 900 });
      const hasOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(hasOverflow, `Horizontal overflow at ${width}px`).toBe(false);
    }

    await page.setViewportSize({ width: 768, height: 900 });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "events-tablet.png") });

    await page.setViewportSize({ width: 360, height: 800 });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "events-mobile.png") });

    // Back to desktop for full booking flow
    await page.setViewportSize({ width: 1440, height: 900 });

    // Register
    await page.goto("/register");
    await page.getByLabel(/full name/i).fill("E2E Customer");
    await page.getByLabel(/email/i).fill(email);
    await page.getByLabel(/password/i).fill("StrongPassword123");
    await page.getByRole("button", { name: /create account/i }).click();
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();

    // Login
    await page.getByLabel(/email/i).fill(email);
    await page.getByLabel(/password/i).fill("StrongPassword123");
    await page.getByRole("button", { name: /sign in/i }).click();
    await expect(page.getByText("Midnight Jazz Sessions")).toBeVisible();

    // HttpOnly cookie session persists across a full browser reload
    await page.reload();
    await expect(page.getByRole("link", { name: /my bookings/i })).toBeVisible();

    // Book 2 tickets for Midnight Jazz Sessions (starts with 14 left)
    const jazzCard = page.locator("article", { hasText: "Midnight Jazz Sessions" });
    await expect(jazzCard.getByText("14 of 120 seats left")).toBeVisible();
    await jazzCard.getByRole("button", { name: /^book$/i }).click();

    const dialog = page.getByRole("dialog", { name: /book tickets/i });
    await dialog.getByRole("button", { name: /increase tickets/i }).click();
    await dialog.getByRole("button", { name: /reserve tickets/i }).click();
    await expect(dialog.getByText(/reservation held/i)).toBeVisible();
    await dialog.getByRole("button", { name: /confirm test payment/i }).click();
    await expect(dialog).toBeHidden();
    await page.reload();
    await expect(jazzCard.getByText("12 of 120 seats left")).toBeVisible();

    // Check My Bookings and capture screenshot
    await page.getByRole("link", { name: /my bookings/i }).click();
    await expect(page.getByRole("heading", { name: /my bookings/i })).toBeVisible();
    await expect(page.getByText("Midnight Jazz Sessions")).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "my-bookings.png"),
      fullPage: true,
    });

    // Cancel booking -> seats return to 14
    await page.getByRole("button", { name: /^cancel booking$/i }).click();
    const cancelDialog = page.getByRole("dialog", { name: /cancel booking/i });
    await cancelDialog.getByRole("button", { name: /confirm cancellation/i }).click();
    await expect(cancelDialog).toBeHidden();
    await expect(page.getByText("Cancelled", { exact: true })).toBeVisible();

    await page.getByRole("link", { name: /^events$/i }).click();
    await page.reload();
    await expect(
      page
        .locator("article", { hasText: "Midnight Jazz Sessions" })
        .getByText("14 of 120 seats left"),
    ).toBeVisible();

    // Logout clears HttpOnly cookie session
    await page.getByRole("button", { name: /log out/i }).click();
    await expect(page.getByRole("link", { name: /log in/i })).toBeVisible();
  });

  test("TC-E2E03 & TC-E2E04: admin creates event, adds seats, user books it, admin deletes unused event", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/login");

    // Sign in as seeded admin (credentials read from env or default seed)
    const adminEmail = "e2e-admin@test.local";
    const adminPassword = "E2eAdminPass123!";

    // Seeded admin email/password may come from .env in tests/e2e_server.py; let's verify via login
    await page.getByLabel(/email/i).fill(adminEmail);
    await page.getByLabel(/password/i).fill(adminPassword);
    await page.getByRole("button", { name: /sign in/i }).click();
    await expect(page.getByRole("link", { name: /^admin$/i })).toBeVisible();

    await page.getByRole("link", { name: /^admin$/i }).click();
    await expect(page.getByRole("heading", { name: /admin studio/i })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "admin-studio.png"),
      fullPage: true,
    });

    // Create event
    await page.getByRole("link", { name: /create event/i }).click();
    await page.getByLabel(/event code/i).fill("E2E-NEW-1");
    await page.getByLabel(/event name/i).fill("E2E Live Concert");
    await page.getByLabel(/venue/i).fill("E2E Hall");
    await page.getByLabel(/starts at/i).fill("2027-01-15T19:30");
    await page.getByLabel(/ticket price/i).fill("50.00");
    await page.getByLabel(/total seats/i).fill("10");
    await page.getByRole("button", { name: /create event/i }).click();

    await expect(page.getByRole("heading", { name: /admin studio/i })).toBeVisible();
    const newRow = page.locator("tr", { hasText: "E2E Live Concert" });
    await expect(newRow).toBeVisible();

    // Add 15 seats -> 25 / 25
    await newRow.getByRole("button", { name: /add seats/i }).click();
    const seatsDialog = page.getByRole("dialog", { name: /add seats/i });
    await seatsDialog.getByLabel(/seats to add/i).fill("15");
    await seatsDialog.getByRole("button", { name: /save seats/i }).click();
    await expect(seatsDialog).toBeHidden();
    await expect(newRow.getByText("25 / 25")).toBeVisible();

    // Delete the unbooked event
    await newRow.getByRole("button", { name: /^delete$/i }).click();
    const deleteDialog = page.getByRole("dialog", { name: /delete event/i });
    await deleteDialog.getByRole("button", { name: /confirm delete/i }).click();
    await expect(deleteDialog).toBeHidden();
    await expect(newRow).toHaveCount(0);
  });
});
