import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

// One folder for the whole run: the config is read again by every worker.
process.env.STUDIO_TEST ??= mkdtempSync(join(tmpdir(), "studio-"));
const port = 4330;

/** The built pages in Chrome, with the real server and stand-ins for the models. */
export default defineConfig({
    testDir: "e2e",
    workers: 2, // one for each file, which has a server of its own
    timeout: 90_000,
    expect: { timeout: 30_000 },
    use: {
        baseURL: `http://127.0.0.1:${port}`,
        channel: "chrome",
        viewport: { width: 1440, height: 1000 },
        launchOptions: { args: ["--autoplay-policy=no-user-gesture-required"] },
        trace: "retain-on-failure",
    },
    webServer: [
        {
            command: `uv run --no-sync python tests/fake_studio.py serve "${join(process.env.STUDIO_TEST, "workspace")}" ${port}`,
            cwd: "..",
            url: `http://127.0.0.1:${port}/api/songs`,
            timeout: 60_000,
        },
        {
            command: `uv run --no-sync python tests/fake_server.py "${join(process.env.STUDIO_TEST, "server", "workspace")}" 4331 4332`,
            cwd: "..",
            url: "http://127.0.0.1:4331/api/songs",
            timeout: 60_000,
        },
    ],
});
