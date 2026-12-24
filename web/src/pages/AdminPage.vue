<script setup lang="ts">
/** The server's health in one page: the computer, the queue, people and their songs, what happened. */
import { computed, onMounted, onUnmounted, ref } from "vue";
import { type Accuracy, type AdminState, admin, type Invited, type LogEntry, type People, type Person, type PersonSong, type QueuedRun, type RunLog } from "../api.ts";
import { clock, count, downloadState, gigabytes, MEMORY, moment, waitsFor } from "../common.ts";
import MeterBar from "../components/MeterBar.vue";
import ModalDialog from "../components/ModalDialog.vue";
import TopBar from "../components/TopBar.vue";
import { ADMIN, CLOSE_PERCENT, INVITATION_HOURS, LONG_PASSWORD } from "../contract.ts";

const now = ref<AdminState | null>(null);
const people = ref<People | null>(null);
const accuracy = ref<Accuracy | null>(null);
const log = ref<LogEntry[]>([]);
const error = ref("");

async function look() {
    try {
        now.value = await admin.state();
        error.value = "";
    } catch (e) {
        error.value = (e as Error).message;
    }
}
async function lookAround() {
    try {
        [people.value, accuracy.value, log.value] = await Promise.all([admin.people(), admin.accuracy(), admin.log()]);
    } catch (e) {
        error.value = (e as Error).message;
    }
}

// What changes by itself is asked often, what means walking every folder seldom, and nothing while nobody looks.
const timers: number[] = [];
onMounted(() => {
    document.title = "Admin · Music Maker";
    void look();
    void lookAround();
    timers.push(window.setInterval(() => document.hidden || look(), 3000), window.setInterval(() => document.hidden || lookAround(), 60_000));
});
onUnmounted(() => timers.forEach(clearInterval));

const refusal = ref("");
const busy = ref(false);
/** Do something, then show the page as it is after it. True when it was done. */
async function act(what: () => Promise<unknown>): Promise<boolean> {
    busy.value = true;
    refusal.value = "";
    let done = true;
    try {
        await what();
    } catch (e) {
        refusal.value = (e as Error).message;
        done = false;
    }
    busy.value = false;
    void look();
    void lookAround();
    return done;
}

// --- the queue ---

function doing(run: QueuedRun): string {
    if (run.job.state === "queued") {
        return waitsFor(run.job.waits);
    }
    if (run.job.download) {
        return downloadState(run.job.download).label;
    }
    return run.step ? `${run.step}, ${Math.round(100 * run.job.fraction)}%` : "Starting";
}

// --- people ---

const open = ref<string | null>(null);
const adding = ref("");
const invited = ref<(Invited & { name: string }) | null>(null);
const copied = ref(false);
/** What waits to be confirmed. */
const sure = ref<{ title: string; text: string; button: string; act: () => Promise<unknown> } | null>(null);
const spaceFor = ref<Person | null>(null);
const space = ref(20);
const address = ref("");
const reading = ref<(RunLog & { title: string }) | null>(null);

function state(p: Person): string {
    if (p.disabled) {
        return "Disabled";
    }
    if (p.active) {
        return p.seen ? `Last signed in ${moment(p.seen)}` : "Never signed in";
    }
    return p.invited ? `Invited, until ${moment(p.invited)}` : "The invitation has expired";
}

async function add() {
    const name = adding.value.trim().toLowerCase();
    if (await act(async () => (invited.value = { ...(await admin.add(name)), name }))) {
        adding.value = "";
    }
}
function invite(name: string) {
    copied.value = false;
    return act(async () => (invited.value = { ...(await admin.invite(name)), name }));
}
async function copy() {
    await navigator.clipboard.writeText(invited.value!.link!);
    copied.value = true;
}
async function confirm() {
    if (await act(sure.value!.act)) {
        sure.value = null;
    }
}
function ask(what: NonNullable<typeof sure.value>) {
    refusal.value = "";
    sure.value = what;
}
const askInvite = (p: Person) =>
    ask({
        title: `New link for ${p.name}?`,
        text: "The password and the earlier link stop working, and every open session of this person ends. Songs stay.",
        button: "Make the link",
        act: () => invite(p.name),
    });
const askDelete = (p: Person) =>
    ask({
        title: `Delete ${p.name}?`,
        text: `This removes the account and ${count(p.songs.length, "song")}, ${gigabytes(p.size)} in all, with every tab. It cannot be undone.`,
        button: `Delete ${p.name}`,
        act: () => admin.remove(p.name),
    });
const askDeleteSong = (p: Person, s: PersonSong) =>
    ask({
        title: `Delete “${s.title}” of ${p.name}?`,
        text: "This removes the recording, the answers, the saved versions and the exported tabs. It cannot be undone.",
        button: "Delete song",
        act: () => admin.removeSong(p.name, s.id),
    });
const askFree = (p: Person, s: PersonSong) =>
    ask({
        title: `Free ${gigabytes(s.results)} of “${s.title}”?`,
        text: "The recording, the answers, the saved versions and the exported tabs stay, and the exported tabs can still be downloaded. To open the song in the studio again it must be processed again.",
        button: "Free the space",
        act: () => admin.freeSong(p.name, s.id),
    });

function askSpace(p: Person) {
    refusal.value = "";
    space.value = Math.round(p.space / 1e9);
    spaceFor.value = p;
}
async function setSpace() {
    if (await act(() => admin.change(spaceFor.value!.name, { space: Math.round(space.value * 1e9) }))) {
        spaceFor.value = null;
    }
}
const read = (p: Person, s: PersonSong) => act(async () => (reading.value = { ...(await admin.runLog(p.name, s.id)), title: s.title }));

const songsSize = computed(() => people.value?.people.reduce((all, p) => all + p.size, 0) ?? 0);
</script>

<template>
    <div class="page">
        <TopBar />
        <main>
            <p v-if="error" role="alert" class="alert">{{ error }}</p>
            <p v-if="refusal && !sure && !spaceFor" role="alert" class="alert">{{ refusal }}</p>

            <section v-if="now" class="meters" aria-label="This computer">
                <MeterBar
                    v-if="now.card"
                    label="Graphics memory"
                    :value="`${gigabytes(now.card.used, MEMORY)} of ${gigabytes(now.card.total, MEMORY)}`"
                    :share="now.card.used / now.card.total"
                    :note="`${now.card.name}, ${now.card.busy}% busy`"
                />
                <MeterBar v-else label="Graphics card" value="None" :share="0" note="Songs are transcribed on the processor." />
                <MeterBar
                    label="Memory"
                    :value="`${gigabytes(now.memory.used, MEMORY)} of ${gigabytes(now.memory.total, MEMORY)}`"
                    :share="now.memory.used / now.memory.total"
                    :low="now.memory.used / now.memory.total > 0.92"
                />
                <MeterBar label="Processor" :value="`${now.processor}%`" :share="now.processor / 100" />
                <MeterBar
                    v-if="people"
                    label="Disk"
                    :value="`${gigabytes(people.disk.free)} free`"
                    :share="1 - people.disk.free / people.disk.total"
                    :low="people.disk.free < 2 * people.disk.floor"
                    :note="`of ${gigabytes(people.disk.total)}; songs ${gigabytes(songsSize)}, models ${gigabytes(people.models)}`"
                />
            </section>

            <section v-if="now" class="stack">
                <div class="row head">
                    <h2>Queue</h2>
                    <div class="row small" role="group" aria-labelledby="places">
                        <span id="places">Runs at once</span>
                        <button
                            v-for="n in now.choices"
                            :key="n"
                            type="button"
                            class="button"
                            :aria-pressed="now.places === n"
                            :disabled="busy"
                            @click="act(() => admin.queue({ places: n }))"
                        >
                            {{ n }}
                        </button>
                        <button type="button" class="button" :disabled="busy" @click="act(() => admin.queue({ paused: !now!.paused }))">
                            {{ now.paused ? "Resume the queue" : "Pause the queue" }}
                        </button>
                    </div>
                </div>
                <p v-if="now.paused" role="status" class="asks">The queue is paused: what runs goes on, nothing new starts.</p>
                <p v-if="!now.queue.length" class="soft">Nothing is running or waiting.</p>
                <ul v-else class="list">
                    <li v-for="run in now.queue" :key="run.number">
                        <div class="wide">
                            <strong>{{ run.title }}</strong>
                            <span class="soft small">{{ run.user }}<template v-if="run.bars">, bars {{ run.bars[0] + 1 }} to {{ run.bars[1] + 1 }} again</template></span>
                        </div>
                        <span class="wide small" :class="{ asks: run.job.waits && run.job.waits.for !== 'place' }">{{ doing(run) }}</span>
                        <span class="times mono">{{ run.job.state === "queued" ? `${moment(run.startsAt)} – ` : "until " }}{{ moment(run.endsAt) }}</span>
                        <div class="row">
                            <button v-if="run.job.waits?.for === 'memory'" type="button" class="button" :disabled="busy" @click="act(() => admin.startAnyway(run.number))">
                                Start anyway
                            </button>
                            <button type="button" class="button" :disabled="busy" :aria-label="`Stop ${run.title} of ${run.user}`" @click="act(() => admin.stop(run.number))">Stop</button>
                        </div>
                    </li>
                </ul>
            </section>

            <section v-if="people" class="stack">
                <div class="row head">
                    <h2>People</h2>
                    <form class="row small" @submit.prevent="add">
                        <label for="new-person">New person</label>
                        <input id="new-person" v-model="adding" class="field" placeholder="name, a to z" autocapitalize="none" autocomplete="off" spellcheck="false" required />
                        <button class="button primary" :disabled="busy">Invite</button>
                    </form>
                </div>
                <p v-if="!people.adminFromElsewhere" class="notice small">
                    The admin's password has fewer than {{ LONG_PASSWORD }} characters, so the admin can come in on this computer only. For a longer one, close the
                    server and run <code>make server-password</code>.
                </p>
                <ul class="list">
                    <li v-for="p in people.people" :key="p.name" class="person">
                        <button type="button" class="who wide" :aria-expanded="open === p.name" :disabled="!p.songs.length" @click="open = open === p.name ? null : p.name">
                            <strong>{{ p.name }}</strong>
                            <span class="soft small">{{ p.songs.length ? count(p.songs.length, "song") : "No songs" }}{{ p.songs.length ? (open === p.name ? ", hide" : ", show") : "" }}</span>
                        </button>
                        <span class="wide small" :class="{ asks: p.disabled || (!p.active && !p.invited) }">{{ state(p) }}</span>
                        <span class="wide small">
                            <span :class="{ over: p.over }">{{ gigabytes(p.size) }}<template v-if="p.name !== ADMIN"> of {{ gigabytes(p.space) }}</template></span>
                            <span class="soft">, {{ gigabytes(p.results) }} intermediate</span>
                        </span>
                        <div v-if="p.name !== ADMIN" class="row">
                            <button type="button" class="button" :disabled="busy" :aria-label="`New link for ${p.name}`" @click="askInvite(p)">New link</button>
                            <button type="button" class="button" :disabled="busy" :aria-label="`Space of ${p.name}`" @click="askSpace(p)">Space</button>
                            <button type="button" class="button" :disabled="busy" :aria-label="`${p.disabled ? 'Enable' : 'Disable'} ${p.name}`" @click="act(() => admin.change(p.name, { disabled: !p.disabled }))">
                                {{ p.disabled ? "Enable" : "Disable" }}
                            </button>
                            <button type="button" class="button quiet" :disabled="busy" :aria-label="`Delete ${p.name}`" @click="askDelete(p)">Delete</button>
                        </div>
                        <span v-else class="soft small">The songs of <code>make studio</code></span>
                        <ul v-if="open === p.name" class="songs">
                            <li v-for="s in p.songs" :key="s.id">
                                <span class="wide">{{ s.title }}</span>
                                <span class="wide small">{{ gigabytes(s.size) }}<span class="soft">, {{ gigabytes(s.results) }} intermediate</span></span>
                                <span class="wide small soft">Changed {{ moment(s.changed) }}</span>
                                <div class="row">
                                    <button v-if="s.failed" type="button" class="button asks" :aria-label="`Why ${s.title} failed`" @click="read(p, s)">Why it failed</button>
                                    <button v-else-if="s.log" type="button" class="button" :aria-label="`Log of the last run of ${s.title}`" @click="read(p, s)">Last log</button>
                                    <button type="button" class="button" :disabled="busy || s.busy || !s.results" :aria-label="`Free the space of ${s.title}`" @click="askFree(p, s)">Free space</button>
                                    <button type="button" class="button quiet" :disabled="busy" :aria-label="`Delete ${s.title}`" @click="askDeleteSong(p, s)">Delete</button>
                                </div>
                            </li>
                        </ul>
                    </li>
                </ul>
            </section>

            <section v-if="people" class="stack">
                <h2>Address</h2>
                <p v-if="people.address">Invitation links begin with <a :href="people.address" target="_blank" rel="noopener noreferrer">{{ people.address }}</a>.</p>
                <p v-else class="asks">The server has no address yet, so it cannot make invitation links. <code>make funnel-on</code> puts it online and sets it.</p>
                <form class="row small" @submit.prevent="act(async () => ((await admin.setAddress(address)), (address = '')))">
                    <label for="address">Set another by hand</label>
                    <input id="address" v-model="address" type="url" class="field address" placeholder="https://name.example.ts.net" required />
                    <button class="button" :disabled="busy">Set</button>
                </form>
            </section>

            <div class="columns">
                <section v-if="accuracy" class="stack">
                    <h2>Estimates</h2>
                    <p v-if="!accuracy.all" class="soft">Nothing measured yet: the first finished run will show how close its estimate was.</p>
                    <template v-else>
                        <p>
                            <strong class="figure">{{ accuracy.lately }} of {{ accuracy.latest.length }}</strong> took what was expected, give or take
                            {{ CLOSE_PERCENT }}%. The aim is 9 of 10.
                            <template v-if="accuracy.all > accuracy.latest.length">Of all the runs so far, {{ accuracy.right }} of {{ accuracy.all }}.</template>
                        </p>
                        <table class="small">
                            <thead>
                                <tr><th>Song</th><th>Expected</th><th>Took</th></tr>
                            </thead>
                            <tbody>
                                <tr v-for="r in accuracy.latest" :key="r.ended + r.song">
                                    <td>{{ r.song }}<span class="soft">, {{ r.user }}</span></td>
                                    <td class="mono">{{ clock(r.expected) }}</td>
                                    <td class="mono" :class="{ asks: !r.right }">{{ clock(r.took) }}</td>
                                </tr>
                            </tbody>
                        </table>
                    </template>
                </section>
                <section class="stack">
                    <h2>What happened</h2>
                    <ol class="log small" tabindex="0" aria-label="The latest entries">
                        <li v-for="(e, n) in log" :key="n">
                            <span class="mono soft">{{ moment(e.time) }}</span>
                            <span><strong>{{ e.who }}</strong> {{ e.what }}<template v-if="e.about">: {{ e.about }}</template></span>
                        </li>
                    </ol>
                </section>
            </div>
        </main>

        <ModalDialog v-if="invited" :title="`Send this link to ${invited.name}`" @close="invited = null">
            <template v-if="invited.link">
                <input class="field mono" :value="invited.link" readonly aria-label="Invitation link" @focus="($event.target as HTMLInputElement).select()" />
                <p class="small">It works once, for {{ INVITATION_HOURS }} hours, and is not shown again. Whoever opens it first chooses the password, so send it privately.</p>
            </template>
            <p v-else>
                The account is ready, but the server has no address to make the link with. Set it under Address, then use “New link” beside {{ invited.name }}.
            </p>
            <template #actions>
                <span v-if="copied" role="status" class="small">Copied</span>
                <button v-if="invited.link" type="button" class="button primary" @click="copy">Copy</button>
                <button type="button" class="button" @click="invited = null">Done</button>
            </template>
        </ModalDialog>
        <ModalDialog v-if="sure" :title="sure.title" @close="sure = null">
            <p>{{ sure.text }}</p>
            <p v-if="refusal" role="alert" class="wrong small">{{ refusal }}</p>
            <template #actions>
                <button type="button" class="button" @click="sure = null">Cancel</button>
                <button type="button" class="button primary" :disabled="busy" @click="confirm">{{ sure.button }}</button>
            </template>
        </ModalDialog>
        <ModalDialog v-if="spaceFor" :title="`Space of ${spaceFor.name}`" @close="spaceFor = null">
            <form id="space" class="row" @submit.prevent="setSpace">
                <label for="gigabytes">Songs may take</label>
                <input id="gigabytes" v-model.number="space" type="number" min="0" max="10000" class="field" required /> GB
            </form>
            <p class="small soft">A song of four minutes takes 500 to 800 MB. Over the limit, songs can still be opened and deleted, not added or run.</p>
            <p v-if="refusal" role="alert" class="wrong small">{{ refusal }}</p>
            <template #actions>
                <button type="button" class="button" @click="spaceFor = null">Cancel</button>
                <button form="space" class="button primary" :disabled="busy">Save</button>
            </template>
        </ModalDialog>
        <ModalDialog v-if="reading" :title="`${reading.error ? 'Why it failed' : 'The last run'}: “${reading.title}”`" @close="reading = null">
            <p v-if="reading.error">{{ reading.error }}</p>
            <pre v-if="reading.lines.length" class="mono" tabindex="0">{{ reading.lines.join("\n") }}</pre>
            <template #actions><button type="button" class="button primary" @click="reading = null">Close</button></template>
        </ModalDialog>
    </div>
</template>

<style scoped>
main {
    width: 100%;
    max-width: 1320px;
    margin: 0 auto;
    padding-top: 36px;
    gap: 48px;
}
.meters {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 28px 40px;
}
.head {
    justify-content: space-between;
    gap: 12px 24px;
}
.head .button {
    min-width: 40px;
}
.list {
    border-bottom: 1px solid var(--line);
}
.list > li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 24px;
    padding: 14px 0;
    border-top: 1px solid var(--line);
}
.wide {
    flex: 1 1 200px;
    min-width: 0;
    overflow-wrap: anywhere;
}
div.wide,
.who {
    display: flex;
    flex-direction: column;
}
.times {
    flex: 0 1 auto;
}
.list .row {
    flex: 0 0 auto;
    max-width: 100%;
}
.who {
    align-items: flex-start;
    min-height: 44px;
    justify-content: center;
    padding: 0;
    border: 0;
    background: none;
    text-align: left;
    cursor: pointer;
}
.who:disabled {
    opacity: 1;
}
.songs {
    flex: 1 1 100%;
    padding: 4px 0 4px 20px;
    border-left: 2px solid var(--line);
}
.songs li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 24px;
    padding: 8px 0;
}
.asks {
    color: var(--doubt);
}
.over {
    color: var(--danger);
}
.field.address {
    flex: 0 1 340px;
    min-width: 0;
}
.columns {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(440px, 100%), 1fr));
    gap: 48px;
}
.figure {
    font-size: 24px;
}
table {
    border-collapse: collapse;
    width: 100%;
}
th,
td {
    padding: 6px 12px 6px 0;
    text-align: left;
    border-bottom: 1px solid var(--line);
    overflow-wrap: anywhere;
}
th {
    font-weight: 400;
    color: var(--soft);
}
.log {
    max-height: 380px;
    overflow: auto;
    border-top: 1px solid var(--line);
    border-bottom: 1px solid var(--line);
}
.log li {
    display: flex;
    gap: 16px;
    padding: 6px 0;
}
.log .mono {
    flex: 0 0 116px;
}
pre {
    margin: 0;
    max-height: 50vh;
    overflow: auto;
    padding: 14px;
    border-radius: 6px;
    background: var(--bg);
}
dialog .field.mono {
    width: 100%;
}
</style>
