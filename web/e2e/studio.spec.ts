import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type Page, test } from "@playwright/test";

const FOLDER = process.env.STUDIO_TEST!;
const project = (song: string, file: string) => join(FOLDER, "workspace", song, file);
const decision = (song: string, name: string) => JSON.parse(readFileSync(project(song, "decisions.json"), "utf8"))[name];

/** Drop a file on the page, as a hand would. */
async function drop(page: Page, name: string): Promise<void> {
    const bytes = readFileSync(join(FOLDER, name)).toString("base64");
    const data = await page.evaluateHandle(
        ([content, title]) => {
            const transfer = new DataTransfer();
            transfer.items.add(new File([Uint8Array.from(atob(content), (c) => c.charCodeAt(0))], title));
            return transfer;
        },
        [bytes, name],
    );
    await page.locator(".drop").dispatchEvent("drop", { dataTransfer: data });
}

async function start(page: Page, name: string, auto = false): Promise<void> {
    await page.goto("/");
    await drop(page, name);
    if (auto) {
        await page.getByRole("button", { name: /Decide alone/ }).click();
    }
    await page.getByRole("button", { name: "Make the tab" }).click();
}

const counter = (page: Page) => page.locator(".steps strong").first();
const note = (page: Page, text: string) => page.locator(".notes svg text", { hasText: new RegExp(`^${text}$`) });

test.describe.configure({ mode: "serial" });

test.beforeEach(({ page }) => {
    page.on("pageerror", (e) => {
        throw e;
    });
});

test("a dropped song is made into a tab, with an answer at each question", async ({ page }) => {
    await start(page, "Tune.wav");

    await test.step("lineup: hear, rename, add, remove", async () => {
        await expect(page.getByRole("heading", { name: "Who is playing?" })).toBeVisible();
        await page.getByRole("button", { name: "Play Guitar" }).click();
        await expect(page.getByRole("button", { name: "Pause Guitar" })).toBeVisible();
        await page.getByRole("button", { name: "Pause Guitar" }).click();

        const names = page.getByRole("textbox", { name: "Name of the instrument" });
        await names.first().fill("Rhythm guitar");
        await names.first().blur();
        await page.getByLabel("Add another instrument").selectOption({ label: "Organ" });
        await expect(page.getByRole("button", { name: "Remove Organ" })).toBeVisible();
        await page.getByRole("button", { name: "Remove Organ" }).click();
        await expect(page.getByRole("button", { name: "Remove Organ" })).toHaveCount(0);
        await page.getByRole("button", { name: "Confirm the lineup" }).click();
    });

    await test.step("rhythm: half the speed and back, another first beat", async () => {
        await expect(page.getByRole("heading", { name: /click fall on the beat/ })).toBeVisible();
        expect(decision("tune", "lineup").parts.map((p: { name: string }) => p.name)).toContain("Rhythm guitar");
        const speed = page.getByRole("textbox", { name: "Beats per minute" });
        await expect(speed).toHaveValue("120");
        await page.getByRole("button", { name: "60", exact: true }).click();
        await expect(speed).toHaveValue("60");
        await page.getByRole("button", { name: "120", exact: true }).click();
        await expect(speed).toHaveValue("120");
        await page.getByRole("button", { name: "Play the song with the click" }).click();
        await expect(page.getByRole("button", { name: "Pause the song with the click" })).toBeVisible();
        await page.getByRole("button", { name: "One beat later" }).click();
        await expect(page.getByText(/Now at 0\.50 seconds|1\.50 seconds before/)).toBeVisible();
        await page.getByRole("button", { name: "One beat earlier" }).click();
        await expect(page.getByText("Now at 0.00 seconds.")).toBeVisible();
        await page.getByRole("button", { name: "Confirm the rhythm" }).click();
    });

    await test.step("parts: the doubtful notes go to the winds", async () => {
        await expect(page.getByRole("heading", { name: /who plays these/ })).toBeVisible();
        const rhythm = decision("tune", "rhythm");
        expect(rhythm).toMatchObject({ bpm: 120, beats_per_bar: 4 });
        expect(rhythm.first_downbeat % 2).toBe(0); // a whole bar later is the same answer
        await expect(page.getByRole("button", { name: /^Keep the suggestion/ })).toContainText("now in rhythm guitar");
        // A click on a picture plays from there, and the volumes change what is playing.
        const head = page.locator(".lane .sound .head").first();
        const wave = page.getByRole("slider", { name: "Play Winds from" });
        const box = (await wave.boundingBox())!;
        await page.mouse.click(box.x + box.width * 0.75, box.y + box.height / 2);
        await expect(page.getByRole("button", { name: /^Pause Winds, Bars 3 to 5/ })).toBeVisible();
        const left = async () => parseFloat((await head.getAttribute("style"))!.match(/left: ([\d.]+)%/)![1]);
        expect(await left()).toBeGreaterThan(70);
        await page.getByRole("slider", { name: "Volume of Winds" }).fill("20");
        await expect(page.getByRole("button", { name: /^Pause Winds/ })).toBeVisible();
        await page.getByRole("button", { name: /^Play both/ }).click();
        await expect(page.getByRole("button", { name: /^Pause both/ })).toBeVisible();
        const notes = (await page.getByRole("slider", { name: "Play the notes from" }).boundingBox())!;
        await page.mouse.click(notes.x + notes.width * 0.1, notes.y + notes.height / 2);
        await expect(page.getByRole("button", { name: /^Pause both/ })).toBeVisible();
        expect(await left()).toBeLessThan(40);
        await page.getByRole("button", { name: /^Pause both/ }).click();
        await page.getByRole("button", { name: /^All winds/ }).click();
        await page.getByRole("button", { name: "Write the tab" }).click();
    });

    await expect(page.getByRole("tab", { name: "Rhythm guitar" })).toBeVisible();
    await expect(page.locator(".notes svg").first()).toBeVisible();
    const score = JSON.parse(readFileSync(project("tune", "stages/arrange/score.json"), "utf8"));
    const horn = (name: string) =>
        score.tracks
            .find((t: { name: string }) => t.name === name)
            .bars.flat()
            .flatMap((b: { notes: { pitch: number; confidence: number }[] }) => b.notes)
            .filter((n: { pitch: number }) => n.pitch >= 70);
    expect(horn("Winds").length).toBeGreaterThan(15);
    // Only doubtful notes were asked about; a sure one may stay.
    expect(horn("Rhythm guitar").filter((n: { confidence: number }) => n.confidence < 1)).toEqual([]);
});

test("solo, mute and repeat", async ({ page }) => {
    await page.goto("/#/song/tune/tab");
    await expect(page.locator(".notes svg").first()).toBeVisible();

    const volume = (name: string) => page.getByRole("slider", { name: `Volume of ${name}` }).locator("xpath=..");
    await page.getByRole("button", { name: "Solo Bass, Recording" }).click();
    await page.getByRole("button", { name: "Solo Bass, Tab, played by the computer" }).click();
    await expect(volume("Drums, Recording")).toHaveClass(/dim/);
    await expect(volume("Bass, Recording")).not.toHaveClass(/dim/);
    // The tab starts silent, and Mute wins over Solo.
    await expect(volume("Bass, Tab, played by the computer")).toHaveClass(/dim/);
    await page.getByRole("button", { name: "Mute Bass, Tab, played by the computer" }).click();
    await expect(volume("Bass, Tab, played by the computer")).not.toHaveClass(/dim/);

    await page.getByRole("spinbutton", { name: "Bars" }).fill("3");
    await page.getByRole("spinbutton", { name: "Bars" }).blur();
    await page.getByRole("button", { name: "Repeat bar 3" }).click();
    await page.getByRole("button", { name: "Play from here" }).click();
    await expect(page.getByRole("button", { name: "Pause from here" })).toBeVisible();
    const place = page.locator(".place");
    await expect(place).toContainText("bar 3, beat 4");
    await expect(place).toContainText("bar 3, beat 1");
    await expect(place).toContainText("bar 3, beat 3");
    await page.getByRole("button", { name: "50%" }).click();
    const before = Date.now();
    await expect(place).toContainText("bar 3, beat 1");
    await expect(place).toContainText("bar 3, beat 4");
    expect(Date.now() - before).toBeGreaterThan(2000); // three beats of 0.5 s at half speed
    await page.getByRole("button", { name: "Pause from here" }).click();
});

test("doubtful notes look different without colour", async ({ page }) => {
    await page.goto("/#/song/tune/tab");
    await expect(page.locator(".doubt").first()).toBeVisible();
    await page.addStyleTag({ content: "html { filter: grayscale(1) }" });
    const { box, plain } = await page.evaluate(() => {
        const mark = document.querySelector(".doubt")!;
        const style = getComputedStyle(mark);
        return { box: [style.borderTopStyle, style.backgroundColor], plain: getComputedStyle(document.querySelector(".score")!).backgroundColor };
    });
    expect(box[0]).toBe("dashed");
    expect(box[1]).not.toBe(plain);
    await page.locator(".score").screenshot({ path: "test-results/greyscale.png" });
});

test("doubts are answered, undone, and a left-out note is added", async ({ page }) => {
    await page.goto("/#/song/tune/tab");
    await expect(page.locator(".doubt").first()).toBeVisible();
    const total = Number(await counter(page).textContent());
    expect(total).toBeGreaterThan(0);
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Is there an E here?" })).toBeVisible();
    await expect(page.getByText(/Bar 2, beat 1 and a quarter, .* string, fret \d+\. Heard in 2 of 4 passes/)).toBeVisible();
    await page.getByRole("button", { name: "No, remove it" }).click();
    await expect(counter(page)).toHaveText(String(total - 1));
    await page.keyboard.press("Control+z");
    await expect(counter(page)).toHaveText(String(total));
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await page.getByRole("button", { name: "Yes, keep it" }).click();
    await expect(counter(page)).toHaveText(String(total - 1));

    // D4 was heard by one pass, at beat 1 and a quarter of bar 4.
    await page.getByRole("spinbutton", { name: "Bars" }).fill("4");
    await page.locator(".seek").focus();
    await page.locator(".seek").fill("6");
    await expect(page.getByRole("heading", { name: "Heard in bar 4 but left out" })).toBeVisible();
    await page.getByRole("button", { name: /^Add D4 at beat 1 and a quarter/ }).first().click();
    await expect(page.getByRole("heading", { name: "Heard in bar 4 but left out" })).toHaveCount(0);
    await page.getByRole("button", { name: "Edit", exact: true }).click();
    await expect(page.getByText(/Bar 4, beat 1 and a quarter, .* string, fret \d+/)).toBeVisible();

    await page.getByRole("button", { name: "Save a version" }).click();
    await expect(page.getByLabel("Version")).toHaveValue("1");
    await expect(page.getByText("Not saved")).toHaveCount(0);
});

test("bars move to another part and back, and the edits reach the exported file", async ({ page, request }) => {
    await page.goto("/#/song/tune/tab");
    await expect(page.getByLabel("Version")).toHaveValue("1"); // the last edited version opens by itself
    await expect(page.locator(".notes svg").first()).toBeVisible();

    await test.step("a fret typed on the keyboard", async () => {
        await page.locator(".paper").press("Control+Home");
        await page.keyboard.press("Control+ArrowRight");
        await page.keyboard.type("19");
        await expect(note(page, "19")).not.toHaveCount(0);
    });

    await test.step("two bars to the winds", async () => {
        await page.getByRole("button", { name: "Edit", exact: true }).click();
        await page.getByRole("spinbutton", { name: "Bars" }).fill("1");
        await page.getByRole("spinbutton", { name: "Bars" }).blur();
        await page.getByRole("spinbutton", { name: "to", exact: true }).fill("2");
        await page.getByRole("spinbutton", { name: "to", exact: true }).blur();
        await page.getByRole("combobox", { name: "Part that gets the notes" }).selectOption({ label: "Winds" });
        await page.getByRole("button", { name: "Move the notes" }).click();
        await expect(note(page, "19")).toHaveCount(0);
        await page.getByRole("button", { name: "Undo" }).click();
        await expect(note(page, "19")).not.toHaveCount(0);
        await page.getByRole("button", { name: "Redo" }).click();
        await expect(note(page, "19")).toHaveCount(0);
    });

    await test.step("leaving asks first", async () => {
        await page.getByRole("link", { name: "All songs" }).click();
        await expect(page.getByRole("heading", { name: "Leave without saving?" })).toBeVisible();
        await page.getByRole("button", { name: "Stay here" }).click();
        await expect(page.getByText("Not saved")).toBeVisible();
    });

    await page.getByRole("button", { name: "Export", exact: true }).click();
    await expect(page.getByRole("heading", { name: "The tab is exported" })).toBeVisible();
    const links = page.getByRole("dialog").getByRole("link");
    await expect(links).toHaveCount(3);
    for (const link of await links.all()) {
        const file = await request.get((await link.getAttribute("href"))!);
        expect(file.ok()).toBe(true);
        expect((await file.body()).length).toBeGreaterThan(500);
    }
    await page.getByRole("button", { name: "Done" }).click();
    await expect(page.getByLabel("Version")).toHaveValue("2");

    await page.reload();
    await page.getByRole("tab", { name: "Winds" }).click();
    await page.getByRole("button", { name: "Edit", exact: true }).click();
    await expect(page.getByText(/^Bar 1, beat/)).toBeVisible();
});

test("changing an earlier answer says what it costs, and edited tabs survive it", async ({ page }) => {
    await page.goto("/#/song/tune/parts");
    await page.getByRole("button", { name: /^All rhythm guitar/ }).click();
    const before = readFileSync(project("tune", "stages/arrange/score.json"), "utf8");
    await page.getByRole("button", { name: "Write the tab" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByRole("heading", { name: "Change the parts?" })).toBeVisible();
    await expect(dialog.getByText("Your edited tabs are safe.")).toBeVisible();
    expect(readFileSync(project("tune", "stages/arrange/score.json"), "utf8")).toBe(before);
    await dialog.getByRole("button", { name: "Change and continue" }).click();
    await expect(page.getByText("The tab was written again.")).toBeVisible();
    await expect(page.getByLabel("Version")).toHaveValue("generated");
    await page.getByLabel("Version").selectOption("2");
    await expect(page.getByText("This version was edited before the tab was written again.")).toBeVisible();
});

test("a reload keeps the progress, and another song waits for its turn", async ({ page }) => {
    await start(page, "Slow.wav", true);
    const stop = page.getByRole("button", { name: "Stop" });
    const now = page.locator("li.now");
    await expect(now).toContainText("30%");
    await page.reload();
    await expect(now).toContainText("30%");
    await start(page, "Broken.wav", true);
    await expect(page.getByRole("heading", { name: "Waiting for Slow to finish" })).toBeVisible();
    await page.goto("/#/song/slow/listen");
    await stop.click();
    await expect(page.getByRole("heading", { name: "This song is not finished" })).toBeVisible();
});

test("a failure shows its reason, and the run continues after the repair", async ({ page }) => {
    await page.goto("/#/song/broken/listen");
    await expect(page.getByRole("alert")).toContainText("the model file is damaged");
    writeFileSync(project("broken", "repaired"), "");
    await page.getByRole("button", { name: "Continue from here" }).click();
    await expect(page.getByRole("tab", { name: "Guitar" })).toBeVisible();
});
