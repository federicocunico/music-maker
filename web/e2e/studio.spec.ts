import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type Page, test } from "@playwright/test";

const FOLDER = process.env.STUDIO_TEST!;
const project = (song: string, file: string) => join(FOLDER, "workspace", song, file);
const decision = (song: string, name: string) => JSON.parse(readFileSync(project(song, "decisions.json"), "utf8"))[name];

/** Drop files on the page, as a hand would. */
async function drop(page: Page, ...names: string[]): Promise<void> {
    const files = names.map((name) => [readFileSync(join(FOLDER, name)).toString("base64"), name]);
    const data = await page.evaluateHandle((given) => {
        const transfer = new DataTransfer();
        for (const [content, title] of given) {
            transfer.items.add(new File([Uint8Array.from(atob(content), (c) => c.charCodeAt(0))], title));
        }
        return transfer;
    }, files);
    await page.locator(".drop").dispatchEvent("drop", { dataTransfer: data });
}

async function start(page: Page, name: string, auto = false): Promise<void> {
    await page.goto("/");
    await drop(page, name);
    await page.getByRole("button", { name: /^Best/ }).click();
    await page.getByRole("button", { name: auto ? /Decide alone/ : /Ask me/ }).click();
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

test("a bar that differs from its repetitions gets a suggestion, taken or kept as it is", async ({ page }) => {
    // The tab may still be loading, which puts the cursor back at the start.
    const toBarSix = () =>
        expect(async () => {
            await page.locator(".seek").focus();
            await page.locator(".seek").fill("10.4");
            await expect(page.getByText("bar 6, beat 1")).toBeVisible({ timeout: 500 });
            await page.waitForTimeout(300);
            await expect(page.getByText("bar 6, beat 1")).toBeVisible({ timeout: 500 });
        }).toPass({ timeout: 15000 });
    await page.goto("/#/song/tune/tab");
    await expect(page.locator(".notes svg").first()).toBeVisible();
    await page.getByLabel("Version").selectOption("generated");
    await expect(page.locator(".notes svg").first()).toBeVisible();
    await toBarSix();
    const suggestions = page.getByRole("region", { name: "Suggestions from repeated bars" });
    await suggestions.getByRole("button", { name: "Show 1 difference that may be on purpose" }).click();
    await expect(suggestions).toContainText("bars 1, 2, 3 and 4 more have B3; this bar has C4. 7 of 8 alike bars.");
    await suggestions.getByRole("button", { name: "Change to B3" }).click();
    await expect(suggestions).toHaveCount(0);
    await page.keyboard.press("Control+z");
    await expect(suggestions).toBeVisible();
    await suggestions.getByRole("button", { name: /^Keep bar 6 as it is/ }).click();
    await expect(suggestions).toHaveCount(0);
    await page.getByRole("button", { name: "Save a version" }).click();
    await expect(page.getByText("Not saved")).toHaveCount(0);
    expect(JSON.parse(readFileSync(project("tune", "edits/rejected.json"), "utf8"))).toEqual(["guitar:5:6:60:59"]);
    // The generated tab does not offer it again either.
    await page.getByLabel("Version").selectOption("generated");
    await expect(page.locator(".notes svg").first()).toBeVisible();
    await toBarSix();
    await expect(suggestions).toHaveCount(0);
});

test("bars are transcribed again from a stem, and the old and new notes are compared", async ({ page }) => {
    await page.goto("/#/song/tune/tab");
    await expect(page.locator(".notes svg").first()).toBeVisible();
    await page.getByRole("tab", { name: "Bass" }).click();
    await page.getByRole("button", { name: "Edit", exact: true }).click();
    await page.getByRole("spinbutton", { name: "Bars" }).fill("3");
    await page.getByRole("spinbutton", { name: "Bars" }).blur();
    await page.getByRole("spinbutton", { name: "to", exact: true }).fill("4");
    await page.getByRole("spinbutton", { name: "to", exact: true }).blur();
    const form = page.getByRole("form", { name: "Transcribe again" });
    await expect(form.getByRole("heading")).toHaveText("Transcribe bars 3 to 4 of Bass again");
    await expect(form.getByLabel("Recording to listen to")).toHaveValue("bass");
    await expect(form.getByRole("checkbox", { name: "Bass" })).toBeChecked();
    await form.getByRole("button", { name: "Listen again" }).click();
    const compare = page.getByRole("region", { name: "Bars transcribed again" });
    await expect(compare).toContainText("Now in the tab: the new notes");
    await compare.getByRole("button", { name: "Hear the notes from before" }).click();
    await expect(compare).toContainText("Now in the tab: the notes from before");
    await compare.getByRole("button", { name: "Keep the notes from before" }).click();
    await expect(compare).toHaveCount(0);
    await expect(form).toBeVisible();
});

test("bars checked by hand are kept as right, and a correct tab can be imported", async ({ page, request }) => {
    await page.goto("/#/song/tune/tab");
    await expect(page.locator(".notes svg").first()).toBeVisible();
    await page.getByRole("button", { name: "Edit", exact: true }).click();
    await page.getByRole("button", { name: "Notes known to be right…" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByRole("spinbutton", { name: "First bar to keep" }).fill("2");
    await dialog.getByRole("spinbutton", { name: "Last bar to keep" }).fill("4");
    await dialog.getByRole("checkbox", { name: "Bass" }).check();
    await dialog.getByRole("button", { name: "Keep as right" }).click();
    await expect(dialog.getByRole("status")).toContainText(/Kept \d+ notes as right/);
    const kept = JSON.parse(readFileSync(project("tune", "reference/1.json"), "utf8"));
    expect(kept.bars).toEqual([2, 4]);
    expect(kept.tracks).toEqual(["bass", "guitar"]);

    const gp = await (await request.get("/api/songs/tune/versions/generated/file")).body();
    await dialog.getByLabel("Guitar Pro file").setInputFiles({ name: "right.gp", mimeType: "application/octet-stream", buffer: gp });
    await dialog.getByRole("button", { name: "Import" }).click();
    await expect(dialog.getByRole("status")).toContainText(/Imported \d+ notes/);
    await expect(dialog.getByRole("listitem")).toHaveCount(2);
    await dialog.getByRole("button", { name: /^Delete right\.gp/ }).click();
    await expect(dialog.getByRole("listitem")).toHaveCount(1);
    await dialog.getByRole("button", { name: "Close" }).click();
    await expect(dialog).toHaveCount(0);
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

test("parts are swapped or merged by hand, and the change can be taken back", async ({ page }) => {
    await page.goto("/#/song/tune/parts");
    await page.getByText("Move, swap or merge parts").click();
    const form = page.locator("details form");
    await form.locator("select").nth(0).selectOption({ label: "Rhythm guitar" });
    await form.locator("select").nth(1).selectOption({ label: "Winds" });
    await form.getByLabel("First bar").fill("1");
    await form.getByLabel("Last bar").fill("2");
    await form.getByRole("button", { name: "Swap" }).click();
    const done = page.locator("details li");
    await expect(done).toHaveText(/Rhythm guitar and Winds swapped,\s+bars 1 to 2/);
    await done.getByRole("button", { name: "Undo" }).click();
    await expect(done).toHaveCount(0);
    await form.getByRole("button", { name: "Merge the whole part" }).click();
    await expect(done).toHaveText(/All of Rhythm guitar into Winds/);
    await done.getByRole("button", { name: "Undo" }).click();
    await expect(done).toHaveCount(0);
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

test("a model download and the whole run each have a bar", async ({ page }) => {
    await start(page, "Download.wav", true);
    const download = page.getByRole("progressbar", { name: "Downloading Fake model, needed only the first time" });
    await expect(download).toHaveAttribute("aria-valuenow", "25");
    await expect(page.getByText("1.0 of 4.0 GB")).toBeVisible();
    const run = page.getByRole("progressbar", { name: "The whole run" });
    expect(Number(await run.getAttribute("aria-valuenow"))).toBeGreaterThan(0);
    await page.screenshot({ path: join(FOLDER, "download.png") });
    await page.goto("/");
    await expect(page.getByText("Downloading Fake model, needed only the first time: 1.0 of 4.0 GB")).toBeVisible();
    await page.goto("/#/song/download/listen");
    await page.getByRole("button", { name: "Stop" }).click();
    await expect(download).toHaveCount(0);
});

test("a failure shows its reason, and the run continues after the repair", async ({ page }) => {
    await page.goto("/#/song/broken/listen");
    await expect(page.getByRole("alert")).toContainText("the model file is damaged");
    writeFileSync(project("broken", "repaired"), "");
    await page.getByRole("button", { name: "Continue from here" }).click();
    await expect(page.getByRole("tab", { name: "Guitar" })).toBeVisible();
});

test("pictures dropped together are the pages of one sheet", async ({ page }) => {
    await page.goto("/");
    await drop(page, "Cutting 2.png", "Cutting 1.png");
    await expect(page.getByRole("button", { name: /^GP from Sheet/ })).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: /^Ask me/ }).click();
    await page.getByRole("button", { name: "Make the tab" }).click();
    await expect(page.getByRole("heading", { name: "Which tracks are these?" })).toBeVisible({ timeout: 30_000 });
    await page.goto("/");
    await expect(page.getByRole("listitem").filter({ hasText: "Sheet, 2 pages" })).toHaveCount(1);
});

const LONG = "Acoustic-Grand-Piano-with-a-name-that-has-no-spaces-and-goes-on-and-on-and-on";
test("a dropped sheet is made into a tab, played without a recording and checked beside its picture", async ({ page }) => {
    await page.goto("/");
    await drop(page, "Sheet.pdf");
    await expect(page.getByRole("button", { name: /^GP from Sheet/ })).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: /^Ask me/ }).click();
    await page.getByRole("button", { name: "Make the tab" }).click();

    await test.step("tracks: split, join and rename", async () => {
        await expect(page.getByRole("heading", { name: "Which tracks are these?" })).toBeVisible();
        const guitar = page.getByRole("group", { name: "Guitar", exact: true });
        await page.getByRole("button", { name: "Split Guitar" }).click();
        await expect(guitar.getByText("Staff", { exact: true })).toBeVisible();
        await guitar.getByRole("combobox", { name: "Join Guitar with" }).selectOption({ index: 1 });
        await expect(guitar.getByText("Staff and tab")).toBeVisible();
        await guitar.getByRole("textbox", { name: "Name" }).fill("Lead");
        await guitar.getByRole("textbox", { name: "Name" }).blur();
        const piano = page.getByRole("group", { name: "Piano", exact: true }).getByRole("textbox", { name: "Name" });
        await piano.fill(LONG);
        await piano.blur();
        await page.getByRole("link", { name: "All songs" }).click();
        await expect(page.getByRole("heading", { name: "Leave without saving?" })).toBeVisible();
        await page.getByRole("button", { name: "Stay here" }).click();
        await page.getByRole("button", { name: "Write the tab" }).click();
    });

    await test.step("tab: the sound moves the sheet, and a doubt that is settled stays so", async () => {
        const sheet = page.getByRole("region", { name: "The sheet" });
        await expect(sheet.getByText("Bar 1 on the sheet, page 1")).toBeVisible();
        expect(decision("sheet", "tracks").tracks[0].name).toBe("Lead");
        await expect(sheet.locator("img")).toHaveJSProperty("complete", true);
        expect(await sheet.locator("img").evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(1000);
        // A name as long as this pushes nothing out of its place.
        await page.getByRole("tab", { name: LONG }).click();
        const mixer = page.getByRole("complementary", { name: "Mixer" });
        expect(await mixer.evaluate((e) => e.scrollWidth - e.clientWidth)).toBe(0);
        const inside = (await mixer.boundingBox())!;
        for (const name of [`Mute ${LONG}, Played by the computer`, `Play ${LONG.toLowerCase()} only`]) {
            const at = (await mixer.getByRole("button", { name }).boundingBox())!;
            expect(at.x + at.width).toBeLessThan(inside.x + inside.width);
        }
        expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
        await page.getByRole("tab", { name: "Lead" }).click();
        await page.getByRole("button", { name: "Play from here" }).click();
        await expect(sheet.getByText("Bar 2 on the sheet, page 1")).toBeVisible();
        // Three seconds, though the sheet repeats its two bars: then the sound has ended.
        await expect(page.getByRole("button", { name: "Play from here" })).toBeVisible({ timeout: 8000 });

        await page.getByRole("button", { name: "Next", exact: true }).click();
        await expect(page.getByText("An unknown sign.")).toBeVisible();
        await page.getByRole("button", { name: "It is right" }).click();
        await expect(page.getByText("Nothing left to check.")).toBeVisible();
        await page.getByRole("button", { name: "Save a version" }).click();
        await expect(page.getByLabel("Version")).toHaveValue("1");
        await page.reload();
        await expect(page.getByText("Nothing left to check.")).toBeVisible();
    });

    await test.step("export: a small file, without a recording", async () => {
        await page.getByRole("button", { name: "Export", exact: true }).click();
        await expect(page.getByRole("dialog").getByRole("link")).toHaveCount(2);
        await expect(page.getByRole("dialog").getByRole("link", { name: /\.gp$/ })).toBeVisible();
    });
});
