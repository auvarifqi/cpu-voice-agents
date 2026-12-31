import { test, expect } from "@playwright/test";
import { resolve } from "node:path";
import { mkdir, writeFile } from "node:fs/promises";

// Exercise the production web app, microphone worklet and real WebSocket without
// touching the user's physical devices. The sample lives in ignored test output.
test.skip(
  process.env.VELA_LIVE !== "1",
  "Needs the local models and production server",
);
test("live English call, interruption and typed follow-up", async ({
  playwright,
  request,
}) => {
  test.setTimeout(120_000);
  const server = "http://127.0.0.1:8000";
  const info = await (await request.get(server + "/api/health")).json();
  expect(info.ready).toBe(true);
  const r = await request.post(server + "/api/tts", {
    data: { text: "What is the capital of France?" },
  });
  expect(r.ok()).toBeTruthy();
  const clip = await r.body();
  expect(clip.toString("ascii", 0, 4)).toEqual("RIFF");
  const file = resolve("test-results/question.wav");
  await mkdir("test-results", { recursive: true });
  // One second of pre-roll and enough trailing silence to avoid a repeat.
  const wav = Buffer.concat([
    clip.subarray(0, 44),
    Buffer.alloc(48000),
    clip.subarray(44),
    Buffer.alloc(48000 * 45),
  ]);
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.writeUInt32LE(wav.length - 44, 40);
  await writeFile(file, wav);
  const browser = await playwright.chromium.launch({
    channel: process.env.CI ? "chromium" : "chrome",
    args: [
      "--use-fake-device-for-media-stream",
      "--use-fake-ui-for-media-stream",
      "--use-file-for-fake-audio-capture=" + file + "%noloop",
      "--mute-audio",
    ],
  });
  try {
    const page = await browser.newPage();
    page.on("pageerror", (err) => console.error(err.message));
    await page.goto(server);
    await expect(page.getByText("Local CPU")).toBeVisible();
    await page.getByText("Start call").click();
    await expect(page.getByText(/capital of france/i)).toBeVisible({
      timeout: 18000,
    });
    await expect(page.getByText(/^Speaking ·/)).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole("log")).toContainText(/Paris/i);
    await page.screenshot({ path: "../.tools/live.png" });
    await page.getByLabel("Stop reply").click();
    await expect(page.getByText(/Listening/)).toBeVisible();
    await page.getByLabel("Message", { exact: true }).fill("Name a color.");
    await page.getByLabel("Send message").click();
    await expect(page.locator("article")).toHaveCount(5, { timeout: 30000 });
    await expect(page.getByText(/^Speaking ·/)).toBeVisible({ timeout: 30000 });
    await page.getByText("End call").click();
    await expect(page.getByText("Start call")).toBeVisible();
  } finally {
    await browser.close();
  }
});
