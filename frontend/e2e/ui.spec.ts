import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => {
  await page.route("**/api/health", (r) =>
    r.fulfill({
      json: {
        ready: true,
        profile: "balanced",
        profiles: ["balanced", "fast"],
        installed: ["balanced"],
        voices: ["af_heart", "bf_emma"],
        tts: true,
      },
    }),
  );
  await page.route("**/api/metrics", (r) =>
    r.fulfill({ json: { "Memory (MB)": 1300 } }),
  );
  await page.routeWebSocket("**/ws/conversation", (ws) =>
    ws.onMessage((data) => {
      if (typeof data !== "string") return;
      const m = JSON.parse(data);
      if (m.type === "text") {
        ws.send(JSON.stringify({ type: "user", text: m.text }));
        ws.send(JSON.stringify({ type: "delta", text: "How about a walk?" }));
        ws.send(JSON.stringify({ type: "done" }));
      }
    }),
  );
  await page.goto("/");
  await expect(page.getByText("Local CPU")).toBeVisible();
});
test("transcript, selectors and settings", async ({ page }) => {
  await page.setViewportSize({ width: 1360, height: 850 });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: "../.tools/desktop.png" });
  await page.getByText("Help me plan my day").click();
  await expect(page.getByText("How about a walk?")).toBeVisible();
  await page.getByRole("button", { name: "Personal assistant" }).click();
  await page.getByRole("button", { name: "English coach" }).click();
  await expect(page.getByText("How about a walk?")).toHaveCount(0);
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await expect(page.getByText("1300")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Text to speech" }).click();
  await expect(page.getByLabel("Text to speak")).toBeVisible();
});
test("mobile layout and mic lifecycle", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "../.tools/mobile.png", fullPage: false });
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBe(390);
  await page.getByText("Start call").click();
  await page.getByLabel("Mute microphone").click();
  await expect(page.getByText(/Muted/)).toBeVisible();
  await page.getByText("End call").click();
  await expect(page.getByText("Start call")).toBeVisible();
});

test("switching languages resets the conversation and keeps each speech draft", async ({
  page,
}) => {
  let language = "en";
  await page.route("**/api/health", (r) =>
    r.fulfill({
      json: {
        ready: true,
        language,
        languages: ["en", "id"],
        profile: "balanced",
        profiles: ["balanced"],
        installed: ["balanced"],
        voices: language === "id" ? ["F1", "M1"] : ["af_heart", "bf_emma"],
        tts: true,
      },
    }),
  );
  await page.route("**/api/profile", (r) => {
    language = r.request().postDataJSON().language;
    return r.fulfill({ json: { profile: "balanced", language } });
  });
  await page.reload();
  await page.getByText("Help me plan my day").click();
  await expect(page.getByText("How about a walk?")).toBeVisible();
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await page.getByRole("dialog").getByLabel("Language").selectOption("id");
  await expect(page.getByText("Asisten pribadi")).toBeVisible();
  await expect(page.getByRole("log")).toContainText("Mau ngobrol");
  await expect(page.getByRole("log")).not.toContainText("How about a walk?");
  await page.getByText("Text to speech", { exact: true }).click();
  const playground = page.locator(".playground");
  await playground
    .getByRole("combobox", { name: "Voice", exact: true })
    .selectOption("M1");
  await playground.getByLabel("Text to speak").fill("Selamat pagi!");
  await playground.getByLabel("Language").selectOption("en");
  await expect(playground.getByLabel("Text to speak")).toHaveValue(/Hello/);
  await playground.getByLabel("Language").selectOption("id");
  await expect(playground.getByLabel("Text to speak")).toHaveValue(
    "Selamat pagi!",
  );
});
