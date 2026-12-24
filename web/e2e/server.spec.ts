/** The server with its two doors: an invited person works from elsewhere, and the admin looks after it. */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { type Browser, expect, type Page, test } from "@playwright/test";

const HOME = "http://127.0.0.1:4331";
const AWAY = "http://127.0.0.1:4332";
const PASSWORD = "a long enough one";
const song = (name: string) => join(process.env.STUDIO_TEST!, "server", name);

test.describe.configure({ mode: "serial" });

/** What the content security policy of the remote door refused, on any page. */
const refused: string[] = [];

async function arrive(browser: Browser, address: string): Promise<Page> {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
    const page = await context.newPage();
    page.on("console", (m) => {
        // An antivirus may add a script of its own to pages without https: the policy stops it, as it should.
        if (/content security policy/i.test(m.text()) && !m.text().includes("kaspersky-labs.com")) {
            refused.push(m.text());
        }
    });
    await page.goto(address);
    return page;
}

/** A person invited by the admin, up to the list of songs. */
async function invite(browser: Browser, home: Page, name: string): Promise<Page> {
    await home.getByLabel("New person").fill(name);
    await home.getByRole("button", { name: "Invite", exact: true }).click();
    const link = await home.getByLabel("Invitation link").inputValue();
    expect(link).toMatch(/^https:\/\/studio\.example\.ts\.net\/#\/invite\/.{40,}$/);
    await home.getByRole("button", { name: "Done" }).click();
    const page = await arrive(browser, AWAY + new URL(link).pathname + new URL(link).hash);
    await expect(page.getByText(`Your name here is ${name}`)).toBeVisible();
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByLabel("The same again").fill(PASSWORD);
    await page.getByRole("button", { name: "Enter the studio" }).click();
    await expect(page.getByText(`Signed in as ${name}`)).toBeVisible();
    expect(page.url()).not.toContain("invite");
    return page;
}

async function make(page: Page, file: string) {
    await page.locator("input[type=file]").setInputFiles(song(file));
    await page.getByRole("button", { name: /Best/ }).click();
    await page.getByRole("button", { name: /Decide alone/ }).click();
    await page.getByRole("button", { name: "Make the tab" }).click();
}

let home: Page;
let marta: Page;

test("the admin invites, and the person makes, hears and downloads a tab", async ({ browser }) => {
    home = await arrive(browser, `${HOME}/#/admin`);
    await expect(home.getByText("The server has no address yet")).toBeVisible();
    await home.getByLabel("Set another by hand").fill("https://studio.example.ts.net");
    await home.getByRole("button", { name: "Set", exact: true }).click();
    await expect(home.getByRole("link", { name: "https://studio.example.ts.net" })).toBeVisible();

    marta = await invite(browser, home, "marta");
    await expect(marta.getByRole("link", { name: "Admin" })).toHaveCount(0);
    await expect(marta.getByText("Your songs will be listed here.")).toBeVisible();
    await make(marta, "Tune.wav");
    await expect(marta.locator(".at-surface svg").first()).toBeVisible({ timeout: 60_000 }); // it opens by itself

    await marta.getByRole("button", { name: "Export" }).click();
    await expect(marta.getByText("Choose what to download:")).toBeVisible();
    const waiting = marta.waitForEvent("download");
    await marta.getByRole("link", { name: "Tune.gp", exact: true }).click();
    const file = await (await waiting).path();
    expect(readFileSync(file).subarray(0, 2).toString()).toBe("PK");
    await marta.getByRole("button", { name: "Done" }).click();

    // The sound comes compressed.
    await marta.goto(`${AWAY}/#/song/tune/listen`);
    const sound = marta.waitForResponse((r) => r.url().includes("/listen/bass"));
    await marta.getByRole("button", { name: "Play Bass" }).click();
    expect((await sound).headers()["content-type"]).toBe("audio/webm");
    await expect(marta.getByRole("button", { name: "Pause Bass" })).toBeVisible();
    await expect(marta.getByText("could not be read")).toHaveCount(0);
    await marta.getByRole("button", { name: "Pause Bass" }).click();
});

test("compressed sound is where the original is, within 5 milliseconds", async () => {
    const found = await marta.evaluate(async () => {
        const get = async (kind: string) => {
            const file = await (await fetch(`/api/songs/tune/${kind}/mix`)).arrayBuffer();
            const size = file.byteLength;
            const sound = await new OfflineAudioContext(2, 1, 44100).decodeAudioData(file);
            return { size, samples: sound.getChannelData(0), length: sound.length };
        };
        const [whole, small] = [await get("audio"), await get("listen")];
        const likeness = (shift: number) => {
            let sum = 0;
            for (let i = 44100; i < 44100 * 4; i++) {
                sum += whole.samples[i] * (small.samples[i + shift] ?? 0);
            }
            return sum;
        };
        let best = 0;
        for (let shift = -2205; shift <= 2205; shift += 1) {
            best = likeness(shift) > likeness(best) ? shift : best;
        }
        return { shift: best / 44100, ratio: small.size / whole.size, difference: (small.length - whole.length) / 44100 };
    });
    expect(Math.abs(found.shift)).toBeLessThan(0.005);
    expect(found.ratio).toBeLessThan(0.2);
    expect(Math.abs(found.difference)).toBeLessThan(0.05);
});

test("two people see only their own, and the admin sees and stops a run", async ({ browser }) => {
    const luca = await invite(browser, home, "luca");
    await make(luca, "Slow.wav");
    await expect(luca.getByRole("heading", { name: "Transcribing the mix" })).toBeVisible({ timeout: 60_000 });

    await marta.goto(`${AWAY}/#/`);
    await expect(marta.getByText("Tab ready")).toBeVisible();
    await expect(marta.getByText("Slow")).toHaveCount(0);
    await make(marta, "Slow.wav");
    await expect(marta.getByRole("heading", { name: "Waiting for its turn, 1 run ahead" })).toBeVisible();
    await expect(marta.getByText(/^Starts at about .+ and is ready at about/)).toBeVisible();
    await expect(marta.getByText("luca")).toHaveCount(0);

    await home.getByRole("button", { name: "Stop Slow of luca" }).click();
    await expect(luca.getByRole("heading", { name: "This song is not finished" })).toBeVisible();
    await expect(marta.getByRole("heading", { name: "Transcribing the mix" })).toBeVisible({ timeout: 60_000 });
    await expect(home.getByText("admin stopped: Slow, of luca")).toBeVisible();
    await home.getByRole("button", { name: "Stop Slow of marta" }).click();
    await expect(home.getByText("Nothing is running or waiting.")).toBeVisible();
});

test("a session that ends leaves the page as it is and asks to sign in", async () => {
    await marta.goto(`${AWAY}/#/song/tune/lineup`);
    const name = marta.getByRole("textbox", { name: "Name of the instrument" }).first();
    await name.fill("Not saved yet");
    await name.blur();
    await expect(name).toHaveValue("Not saved yet");
    await marta.context().clearCookies();
    await marta.getByLabel("Add another instrument").selectOption({ label: "Organ" }); // asks the server
    const dialog = marta.getByRole("dialog", { name: "Sign in again to go on" });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByLabel("Name")).toHaveValue("marta");
    for (let i = 0; i < 4; i++) {
        await marta.keyboard.press("Escape"); // the browser closes it at the second, whatever the page wants
    }
    await expect(dialog).toBeVisible();
    await dialog.getByLabel("Password").fill("wrong");
    await dialog.getByRole("button", { name: "Sign in" }).click();
    await expect(dialog.getByText("This name and password do not match.")).toBeVisible();
    await dialog.getByLabel("Password").fill(PASSWORD);
    await dialog.getByRole("button", { name: "Sign in" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(name).toHaveValue("Not saved yet");
});

test("signing out leaves the sign-in page, and a disabled person stays out", async () => {
    await marta.goto(`${AWAY}/#/`);
    await marta.getByRole("button", { name: "Sign out" }).click();
    await expect(marta.getByRole("button", { name: "Sign in" })).toBeVisible();
    await home.getByRole("button", { name: "Disable marta" }).click();
    await expect(home.getByRole("button", { name: "Enable marta" })).toBeVisible();
    await marta.getByLabel("Name").fill("marta");
    await marta.getByLabel("Password").fill(PASSWORD);
    await marta.getByRole("button", { name: "Sign in" }).click();
    await expect(marta.getByText("This name and password do not match.")).toBeVisible();
});

test("the pages fit a phone", async () => {
    const songs = await home.context().newPage();
    await songs.goto(`${HOME}/#/`);
    await expect(songs.getByText("Drop a song here")).toBeVisible();
    for (const [page, name] of [[marta, "sign-in"], [home, "admin"], [songs, "songs"]] as const) {
        for (const width of [380, 360, 320]) {
            await page.setViewportSize({ width, height: 800 });
            const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
            expect(over, `${name} at ${width}`).toBeLessThanOrEqual(0);
        }
    }
});

test("nothing was refused by the content security policy", () => {
    expect(refused).toEqual([]);
});
