let ALL_SECTIONS = [];
let SCHEDULED_IDS = new Set();
let TOP_SUGGESTIONS = [];
let OTHER_SUGGESTIONS = [];

function normalize(value) {
    return String(value ?? "").toUpperCase().replace(/AREA\s+(\d+)/g,"AREA$1").replace(/\s+/g," ").trim();
}

function formatTime(minutes) {
    if (minutes === null || minutes === undefined) {
        return "TBA";
    }
    const value = Number(minutes);
    const hour24 = Math.floor(value / 60);
    const minute = value % 60;
    const suffix = hour24 >= 12 ? "PM" : "AM";

    let hour = hour24 % 12;
    if (hour === 0) {
        hour = 12;
    }
    return (
        `${hour}:`
        +
        `${String(minute).padStart(2, "0")} `
        +
        `${suffix}`
    );
}

function formatDays(days) {
    if (!days) {
        return "Days TBA";
    }
    const names = {
        M: "Mon",
        T: "Tue",
        W: "Wed",
        R: "Thu",
        F: "Fri",
        S: "Sat",
        U: "Sun"
    };
    const output = [];

    for (const code of String(days).toUpperCase()) {
        if (names[code]) {
            output.push(
                names[code]
            );
        }
    }
    return (output.length > 0 ? output.join("/") : days);
}


function sectionSearchText(section) {
    const meetings =(section.meetings|| []).map(
        meeting =>
            [
                meeting.days,
                meeting.location,
                meeting.meeting_type,
                ...(
                    meeting.instructors || []
                )
            ].join(" ")
    ).join(" ");
    return normalize(
        [
            section.subject,
            section.course_number,
            section.section_number,
            section.title,
            section.crn,

            `${section.subject} `
            +
            `${section.course_number}`,

            `${section.subject} `
            +
            `${section.course_number}-`
            +
            `${section.section_number}`,

            meetings
        ].join(" ")
    );
}

function matchesSearch(section,query) {
    const normalized = normalize(query);
    if (!normalized) {
        return true;
    }
    if (normalized.startsWith("AREA")) {
        return (Array.isArray(section._areas) && section._areas.includes(normalized));
    }
    const haystack = sectionSearchText(section);

    return normalized
        .split(" ")
        .every(
            term =>
                haystack.includes(
                    term
                )
        );
}

function createMeetingElements(section) {
    const container = document.createElement("div");
    container.className = "meeting-list";
    const meetings = section.meetings || [];
    if (meetings.length === 0) {
        const row = document.createElement("div");
        row.className ="meeting-row";
        row.textContent ="Meeting information TBA";
        container.appendChild(row);
        return container;
    }

    for (const meeting of meetings) {
        const row = document.createElement("div");

        row.className = "meeting-row";
        const schedule = document.createElement("div");
        schedule.className = "meeting-schedule";
        if (meeting.meeting_type) {
            const type = document.createElement("span");
            type.className = "meeting-type";
            type.textContent = meeting.meeting_type;
            schedule.appendChild(type);
        }
        const time =document.createElement("span");
        time.className = "meeting-time";

        const timeText =
            (meeting.start_time === null || meeting.end_time === null) ? "Time TBA": (`${formatTime(meeting.start_time)}`+"–"+`${formatTime(meeting.end_time)}`);

        time.textContent = `${formatDays(meeting.days)} · ` + `${timeText}`;
        schedule.appendChild(time);

        const instructor = document.createElement("div");
        instructor.className ="meeting-instructor";
        const instructors = meeting.instructors || [];
        instructor.textContent =
            instructors.length > 0
                ? instructors.join(", ")
                : "Instructor TBA";
        row.appendChild(schedule);

        row.appendChild(instructor);

        container.appendChild(row);
    }
    return container;
}

function createCourseCard(section) {
    const card =
        document.createElement(
            "article"
        );

    card.className =
        "course-card";

    if (SCHEDULED_IDS.has(section.section_id)) {
        card.classList.add(
            "scheduled"
        );
    }

    const topRow =
        document.createElement(
            "div"
        );

    topRow.className = "course-top-row";

    const title = document.createElement("h3");
    title.className = "course-title";

    title.textContent = section.title || "Untitled Course";
    const code =
        document.createElement(
            "div"
        );
    code.className ="course-code";

    code.textContent =
        `${section.subject} `
        +
        `${section.course_number}-`
        +
        `${section.section_number}`;
    topRow.appendChild(title);
    topRow.appendChild(code);

    const meta =
        document.createElement(
            "div"
        );
    meta.className ="course-meta";
    const values = [
        `CRN ${section.crn}`
    ];

    if (section.credit_hours !== null && section.credit_hours !== undefined) {
        values.push(
            `${section.credit_hours} `
            +
            (
                Number(
                    section.credit_hours
                ) === 1
                    ? "credit"
                    : "credits"
            )
        );
    }
    meta.textContent =values.join(" · ");
    const actions = document.createElement("div");
    actions.className = "course-actions";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "add-button";
    if (SCHEDULED_IDS.has(section.section_id)) {
        button.textContent ="Added";
        button.disabled =true;
    } else {
        button.textContent = "Add to Schedule";
        button.addEventListener(
            "click",
            async () => {
                button.disabled =
                    true;
                const added = await addSection(
                    section.section_id
                );
                if(!added) {
                    button.disabled = false;
                }
            }
        );
    }
    actions.appendChild(button);
    card.appendChild(topRow);
    card.appendChild(meta);
    card.appendChild(
        createMeetingElements(
            section
        )
    );
    card.appendChild(actions);

    return card;
}

function renderSearchResults() {
    const input =
        document.getElementById(
            "course-search"
        );
    const results =
        document.getElementById(
            "course-results"
        );
    const count =
        document.getElementById(
            "result-count"
        );
    const matching =
        ALL_SECTIONS.filter(
            section =>
                matchesSearch(
                    section,
                    input.value
                )
        );
    results.innerHTML ="";
    count.textContent =`${matching.length} results`;

    if (matching.length === 0) {
        const message = document.createElement("p");
        message.className = "empty-message";
        message.textContent ="No matching sections.";
        results.appendChild(message);
        return;
    }

    for (const section of matching) {
        results.appendChild(
            createCourseCard(
                section
            )
        );
    }
}

function createScheduleCard(section) {
    const card =document.createElement("article");
    card.className ="schedule-card";
    const information = document.createElement("div");

    const title = document.createElement("h3");
    title.className = "schedule-card-title";
    title.textContent = section.title;

    const code =document.createElement("div");
    code.className = "schedule-card-code";
    code.textContent =
        `${section.subject} `
        +
        `${section.course_number}-`
        +
        `${section.section_number}`;

    const meetings = document.createElement("div");
    meetings.className = "schedule-meetings";
    for (const meeting of section.meetings || []) {
        const row = document.createElement("div");
        row.className = "schedule-meeting";

        row.textContent =
            `${formatDays(meeting.days)} · `
            +
            (
                meeting.start_time === null
                ||
                meeting.end_time === null

                    ? "Time TBA"

                    : (
                        `${formatTime(meeting.start_time)}`
                        +
                        "–"
                        +
                        `${formatTime(meeting.end_time)}`
                    )
            )
            +
            (
                meeting.location
                    ? ` · ${meeting.location}`
                    : ""
            );
        meetings.appendChild(row);
    }
    information.appendChild(title);
    information.appendChild(code);
    information.appendChild(meetings);
    const removeButton = document.createElement("button");

    removeButton.type ="button";
    removeButton.className ="remove-button";
    removeButton.textContent ="Remove";
    removeButton.addEventListener(
        "click",
        async () => {
            await removeSection(
                section.section_id
            );
        }
    );

    card.appendChild(information);
    card.appendChild(removeButton);
    return card;
}
async function refreshSchedule() {
    const response = await fetch("/api/tools/get_schedule");

    const data =await response.json();
    const container = document.getElementById("schedule-results");
    container.innerHTML = "";
    if (!response.ok || !data.success) {
        container.innerHTML =
            `<p class="empty-message">
                Could not load schedule.
            </p>`;

        return;
    }
    SCHEDULED_IDS =
        new Set(data.sections.map(
            section =>
                section.section_id
            )
        );

    if (data.sections.length === 0) {
        container.innerHTML =
            `<p class="empty-message">
                Your schedule is empty.
            </p>`;
        renderSearchResults();
        renderSuggestions();
        return;
    }
    for (const section of data.sections) {
        container.appendChild(createScheduleCard(section));
    }
    renderSearchResults();
    renderSuggestions();
}
async function addSection(sectionID) {
    const response =
        await fetch(
            "/api/tools/add_to_schedule",
            {
                method:
                    "POST",

                headers: {
                    "Content-Type":
                        "application/json"
                },

                body:
                    JSON.stringify(
                        {
                            section_id:
                                sectionID
                        }
                    )
            }
        );
    const data = await response.json();
    if (!response.ok || !data.success) {
        alert(data.error || "Could not add section.");
        return;
    }
    await refreshSchedule();
    return true;
}

async function removeSection(sectionID) {
    const response =
        await fetch(
            "/api/tools/remove_from_schedule",
            {
                method:
                    "POST",

                headers: {
                    "Content-Type":
                        "application/json"
                },

                body:
                    JSON.stringify(
                        {
                            section_id:
                                sectionID
                        }
                    )
            }
        );
    const data = await response.json();
    if (!response.ok || !data.success) {
        alert(
            data.error
            ||
            "Could not remove section."
        );
        return;
    }
    await refreshSchedule();
}

async function loadAllSections() {
    const sectionMap = new Map();
    for (const subject of window.NMT_SUBJECTS || []) {
        const response =
            await fetch(
                "/api/tools/search_courses"
                +
                "?query="
                +
                encodeURIComponent(
                    subject
                )
            );

        const data = await response.json();

        if (!response.ok || !data.success) {
            continue;
        }

        for (const section of data.sections) {
            section._areas = section._areas || [];
            sectionMap.set(section.section_id,section);
        }
    }

    for (const area of window.NMT_REQUIREMENTS || []) {
        const response =
            await fetch(
                "/api/tools/search_courses"
                +
                "?query="
                +
                encodeURIComponent(
                    area
                )
            );
        const data = await response.json();
        if (!response.ok || !data.success) {
            continue;
        }
        for (const section of data.sections) {
            const stored = sectionMap.get(section.section_id);
            if (!stored) {
                continue;
            }
            if (!stored._areas.includes(area)) {
                stored._areas.push(area);
            }
        }
    }
    ALL_SECTIONS =Array.from(sectionMap.values());
    ALL_SECTIONS.sort(
        (
            a,
            b
        ) => {
            const aKey =
                `${a.subject} `
                +
                `${a.course_number} `
                +
                `${a.section_number}`;

            const bKey =
                `${b.subject} `
                +
                `${b.course_number} `
                +
                `${b.section_number}`;

            return aKey.localeCompare(
                bKey
            );
        }
    );
}

document.addEventListener(
    "DOMContentLoaded",
    async () => {
        const input = document.getElementById("course-search");
        const clear = document.getElementById("clear-search");
        input.addEventListener("input",renderSearchResults);
        loadSavedColors();
        buildTimeLabels();
        document.getElementById("agent-form").addEventListener("submit", submitAgentForm);
        document.getElementById("export-schedule").addEventListener("click", exportSchedule);

        const importFile = document.getElementById("import-file");
        document.getElementById("import-schedule").addEventListener("click", () => importFile.click());
        importFile.addEventListener("change", async () => {
            if (importFile.files.length > 0) {
                await importScheduleFile(importFile.files[0]);
            }
            // Clear the choice so that the same file can be picked again
            importFile.value = "";
        });

        document.getElementById("schedule-notice-close").addEventListener("click", () => {
            document.getElementById("schedule-notice").hidden = true;
        });


        clear.addEventListener(
            "click",
            () => {
                input.value = "";
                renderSearchResults();
                input.focus();
            }
        );
        try {
            await Promise.all(
                [
                    loadAllSections(),
                    refreshSchedule(),
                ]
            );
            renderSearchResults();
        } catch (error) {
            console.error(error);
            document.getElementById("course-results").innerHTML =
                `<p class="empty-message">
                    Course data could not be loaded.
                </p>`;
        }
    }
);

//==================== ADDITIONAL FUNCTIONS ====================//

function createSuggestionCard(section) {
    // looks the same as a search result, so reuse it
    const card = createCourseCard(section);
    card.classList.add("suggestion");

    // If the agent had to relax a constraint to find this section, say so on card
    if (section.relaxed_constraint) {
        const note = document.createElement("div");
        note.className = "suggestion-note";
        note.textContent = "Relaxed: " + section.relaxed_constraint.replace(/_/g, " ");
        card.insertBefore(note, card.querySelector(".course-actions"));
    }

    // Once a suggestion is on the schedule, swap from Added -> Remove button
    if (SCHEDULED_IDS.has(section.section_id)) {
        const actions = card.querySelector(".course-actions");
        actions.innerHTML = "";

        const removeButton = document.createElement("button");
        removeButton.type = "button";
        removeButton.className = "remove-button";
        removeButton.textContent = "Remove from Schedule";
        removeButton.addEventListener("click", async () => {
            removeButton.disabled = true;
            await removeSection(section.section_id);
        });
        actions.appendChild(removeButton);
    }

    return card;
}

function renderSuggestions() {
    const container = document.getElementById("agent-suggestions");
    container.innerHTML = "";

    if (TOP_SUGGESTIONS.length === 0 && OTHER_SUGGESTIONS.length === 0) {
        return;
    }

    // Render top 5 first
    if (TOP_SUGGESTIONS.length > 0) {
        const topHeading = document.createElement("h3");
        topHeading.textContent = `Top ${TOP_SUGGESTIONS.length} Suggested Sections:`;
        container.appendChild(topHeading);
        
        TOP_SUGGESTIONS.forEach((section, index) => {
            const card = createSuggestionCard(section);

            const rank = document.createElement("div");
            rank.className = "suggestion-rank";
            rank.textContent = `#${index + 1}`;
            card.insertBefore(rank, card.firstChild);

            container.appendChild(card);
        });
    }

    // THen render the rest
    if (OTHER_SUGGESTIONS.length > 0) {
        const otherHeading = document.createElement("h3");
        otherHeading.textContent = `Other Valid Sections`;
        container.appendChild(otherHeading);

        for (const section of OTHER_SUGGESTIONS) {
            container.appendChild(createSuggestionCard(section));
        }
    }

}

function renderTrace(trace) {
    const container = document.getElementById("agent-trace");
    container.innerHTML = "";

    if (!trace || trace.length === 0) {
        return;
    }

    const details = document.createElement("details");
    details.className = "agent-trace";

    const summary = document.createElement("summary");
    summary.textContent = `Agent steps (${trace.length} tool calls)`;
    details.appendChild(summary);

    const list = document.createElement("ol");
    for (const step of trace) {
        const item = document.createElement("li");

        let text = `Iteration ${step.iteration}: ${step.tool} ${JSON.stringify(step.input)} \u2192 `;
        text += step.success ? "ok" : `failed: ${step.error || "unknown error"}`;
        
        if (step.section_count !== null) {
            text += ` (${step.section_count} sections)`;
        }
        if (step.relaxed_constraint) {
            text += `, relaxed ${step.relaxed_constraint.replace(/_/g, " ")}`;
        }

        item.textContent = text;
        list.appendChild(item);
    }

    details.appendChild(list);
    container.appendChild(details);
}

async function submitAgentForm(event) {
    // Stop the browser from reloading the page
    event.preventDefault();

    const form = event.target;
    const button = form.querySelector(".agent-button");
    const status = document.getElementById("agent-status");
    const responseBox = document.getElementById("agent-response");
    const message = document.getElementById("agent-message");

    const values = new FormData(form);
    const payload = {
        requirement_section: values.get("requirement_section"),
        minimum_credits: values.get("minimum_credits"),
        earliest_start: values.get("earliest_start"),
        latest_end: values.get("latest_end"),
        avoid_days: values.getAll("avoid_days")
    };

    // Clear the previous run and show that the agent is working on their request
    TOP_SUGGESTIONS = [];
    OTHER_SUGGESTIONS = [];
    renderSuggestions();
    renderTrace([]);
    responseBox.hidden = true;
    status.className = "agent-status";
    status.textContent = "The agent is cooking. Please wait...";
    button.disabled = true;
    button.textContent = "Searching...";

    try {
        const response = await fetch("/api/agent", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload),
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            status.className = "agent-status error";
            status.textContent = data.error || "The agent could not finish.";
            return;
        }

        // textContent because the message was written by an AI model
        status.textContent = "";
        message.textContent = data.message;
        responseBox.hidden = false;

        TOP_SUGGESTIONS = data.top_suggestions || [];
        OTHER_SUGGESTIONS = data.other_suggestions || [];
        renderSuggestions();
        renderTrace(data.trace);

    } catch (error) {
        console.error(error);
        status.className = "agent-status error";
        status.textContent = "Could not reach the server. Please try again.";
    } finally {
        button.disabled = false;
        button.textContent = "Suggest Course";
    }
}

//==================== CALENDAR ====================//

// Calendar columns
const CALENDAR_DAYS = ["M", "T", "W", "R", "F"];

// One hue per class.
const CALENDAR_HUES = [215, 4, 140, 28, 275, 180, 328, 48, 245, 90];

// Which color each section uses, so that a class keeps its color
const SECTION_COLORS = new Map();
let calendarPositioned = false;

function sectionCode(section) {
    return `${section.subject} ${section.course_number}-${section.section_number}`;
}

// Short time range for calendar cards
function formatTimeRange(start, end) {
    const parts = minutes => {
        const hour24 = Math.floor(minutes / 60) % 24;
        const hour = hour24 % 12 === 0 ? 12 : hour24 % 12;
        return {
            clock: `${hour}:${String(minutes % 60).padStart(2, "0")}`,
            suffix: hour24 >= 12 ? "pm" : "am",
        };
    };

    const from = parts(start);
    const to = parts(end);

    if (from.suffix === to.suffix) {
        return `${from.clock}\u2013${to.clock}${to.suffix}`;
    }
    return `${from.clock}${from.suffix}\u2013${to.clock}${to.suffix}`;
}

// Creates the hour labels down the left side of the calendar (FROM 12AM -> 12AM)
function buildTimeLabels() {
    const container = document.getElementById("calendar-times");
    container.innerHTML = "";

    for (let hour = 0; hour <= 24; hour++) {
        const label = document.createElement("div");
        label.className = "calendar-time-label";
        label.style.top = `calc(${hour} * var(--hour-height))`;
        label.textContent = `${hour % 12 === 0 ? 12 : hour % 12} ${hour % 24 >= 12 ? "PM" : "AM"}`;
        container.appendChild(label);
    }
}

// Saves/load colors so that classes keep their color when the page is reloaded
function loadSavedColors() {
    try {
        const saved = JSON.parse(localStorage.getItem("nmtSectionColors") || "[]");
        for (const [id, index] of saved) {
            SECTION_COLORS.set(id, index);
        }
    } catch (error) {
        console.error(error);
    }
}

function saveColors() {
    try {
        localStorage.setItem("nmtSectionColors", JSON.stringify([...SECTION_COLORS]));
    } catch (error) {
        console.error(error)
    }
}

// Gives every class on the schedule its own color
function assignColors(sections) {
    const present = new Set(sections.map(section => section.section_id));

    // Free colors of classes that were removed
    for (const id of [...SECTION_COLORS.keys()]) {
        if (!present.has(id)) {
            SECTION_COLORS.delete(id);
        }
    }

    for (const section of sections) {
        if (SECTION_COLORS.has(section.section_id)) {
            continue;
        }

        const used = new Set(SECTION_COLORS.values());
        let index = 0;
        while (used.has(index)) {
            index++;
        }
        SECTION_COLORS.set(section.section_id, index)
    }
    
    saveColors();
}

function colorHue(sectionID) {
    return CALENDAR_HUES[(SECTION_COLORS.get(sectionID) || 0) % CALENDAR_HUES.length];
}

// One meeting of one section, drawn in its day column
function createCalendarBlock(section, meeting) {
    const code = sectionCode(section);
    const location = (meeting.location || "").trim() || "TBA";
    const range = formatTimeRange(meeting.start_time, meeting.end_time)

    const block = document.createElement("div");
    block.className = "calendar-block";

    // The column is 24 hours tall, so percentages of a day line up with the hour lines
    block.style.top = `${(meeting.start_time / 1440) * 100}%`;
    block.style.height = `${((meeting.end_time - meeting.start_time) / 1440) * 100}%`;
    block.style.setProperty("--hue", colorHue(section.section_id));
    block.title = `${code} - ${section.title}\n${range}\n${location}` + (meeting.meeting_type ? `\n(${meeting.meeting_type})` : "");

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "calendar-block-remove";
    remove.textContent = "\u00d7";
    remove.title = `Remove ${code} from schedule`;
    remove.setAttribute("aria-label", `Remove ${code} from schedule`);
    remove.addEventListener("click", async () => {
        remove.disabled = true;
        await removeSection(section.section_id);
    });

    const codeLine = document.createElement("div");
    codeLine.className = "calendar-block-code";
    codeLine.textContent = code;

    const timeLine = document.createElement("div");
    timeLine.className = "calendar-block-time";
    timeLine.textContent = range;

    const locationLine = document.createElement("div");
    locationLine.className = "calendar-block-location";
    locationLine.textContent = location;

    block.append(remove, codeLine, timeLine, locationLine);
    return block;
}

function createLegendChip(section) {
    const chip = document.createElement("span");
    chip.className = "legend-chip";
    chip.style.setProperty("--hue", colorHue(section.section_id));
    chip.title = `${section.title} (${section.credit_hours ?? "?"} credits)`;

    const swatch = document.createElement("span");
    swatch.className = "legend-swatch";

    const text = document.createElement("span");
    text.textContent = sectionCode(section);

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "legend-remove";
    remove.textContent = "\u00d7";
    remove.title = `Remove ${sectionCode(section)} from schedule`;
    remove.setAttribute("aria-label", `Remove ${sectionCode(section)} from schedule`);
    remove.addEventListener("click", async () => {
        remove.disabled = true;
        await removeSection(section.section_id);
    });

    chip.append(swatch, text, remove);
    return chip;
}

// Redraws everything about the schedule
function renderCalendar(sections) {
    assignColors(sections);

    for (const day of CALENDAR_DAYS) {
        document.querySelector(`.calendar-day[data-day="${day}"]`).innerHTML = "";
    }

    // Meetings that cannot be drawn are listed instead
    const offCalendar = new Set();
    let earliest = null;

    for (const section of sections) {
        const code = sectionCode(section);

        for (const meeting of section.meetings || []) {
            const days = String(meeting.days || "").toUpperCase();
            const weekdays = CALENDAR_DAYS.filter(day => days.includes(day));
            const weekend = ["S", "U"].filter(day => days.includes(day))
            const hasTime = Number.isFinite(meeting.start_time) && Number.isFinite(meeting.end_time) && meeting.end_time > meeting.start_time;

            if (weekdays.length === 0 || !hasTime) {
                const when = hasTime ? formatTimeRange(meeting.start_time, meeting.end_time) : "time TBA";
                offCalendar.add(`${code} (${formatDays(meeting.days)}, ${when})` + (weekdays.length === 0 && weekend.length > 0 ? " - weekends are not shown" : ""));
                continue;
            }

            if (weekend.length > 0) {
                offCalendar.add(`${code} also meets ${formatDays(weekend.join(""))} (Weekends are not shown)`);
            }

            for (const day of weekdays) {
                document.querySelector(`.calendar-day[data-day="${day}"]`).appendChild(createCalendarBlock(section, meeting));
            }

            if (earliest === null || meeting.start_time < earliest) {
                earliest = meeting.start_time;
            }

        }
    }

    // Color chips
    const legend = document.getElementById("schedule-legend");
    legend.innerHTML = "";
    if (sections.length === 0) {
        const hint = document.createElement("span");
        hint.className = "schedule-hint";
        hint.textContent = "Your schedule is empty. Add a course to see it on the calendar!"
        legend.appendChild(hint);
    }
    for (const section of sections) {
        legend.appendChild(createLegendChip(section));
    }

    // Total Credits
    const credits = sections.reduce((total, section) => total + (Number(section.credit_hours) || 0), 0);
    document.getElementById("schedule-summary").textContent = sections.length === 0 ? "" : `${sections.length} ${sections.length === 1 ? "class" : "classes"} \u00b7 ${Number(credits.toFixed(1))} credits`;

    // "Not on the calendar" note
    const note = document.getElementById("schedule-offgrid");
    note.hidden = offCalendar.size === 0;
    note.textContent = offCalendar.size === 0 ? "" : "Not on the calendar: " + [...offCalendar].join("; ");

    // Starts the view just above the first class
    if (!calendarPositioned) {
        const startMinutes = earliest === null ? 7 * 60: earliest;
        const scroller = document.getElementById("schedule-results");
        const hourHeight = parseFloat(getComputedStyle(scroller).getPropertyValue("--hour-height")) || 60;
        scroller.scrollTop = Math.max(0, (startMinutes - 60) * hourHeight / 60);

        if (earliest !== null) {
            calendarPositioned = true;
        }
    }
}   


async function refreshSchedule() {
    const response = await fetch("/api/tools/get_schedule");
    const data = await response.json();

    if (!response.ok || !data.success) {
        document.getElementById("schedule-summary").textContent = "Could not load the schedule.";
        return;
    }

    SCHEDULED_IDS = new Set(data.sections.map(section => section.section_id));

    renderCalendar(data.sections);
    renderSearchResults();
    renderSuggestions();
}

//==================== IMPORT / EXPORT ====================//

// Show message above calender. Type = "success", "warning", or "error"
function showScheduleNotice(title, lines, type) {
    const notice = document.getElementById("schedule-notice");
    const body = document.getElementById("schedule-notice-body");
    body.textContent = "";

    const heading = document.createElement("strong");
    heading.textContent = title;
    body.appendChild(heading);

    for (const line of lines) {
        const row = document.createElement("div");
        row.textContent = line;
        body.appendChild(row);
    }

    notice.className = `schedule-notice ${type}`;
    notice.hidden = false;
}

// Downloads schedule as a .json
async function exportSchedule() {
    const button = document.getElementById("export-schedule");
    button.disabled = true;

    try {
        const response = await fetch("/api/schedule/export");

        if (!response.ok) {
            const data = await response.json().catch(() => ({}));
            showScheduleNotice("Could not export your schedule", [data.error || "Something went wrong."], "error")
            return;
        }

        // Turn the answer into a file
        const url = URL.createObjectURL(await response.blob());
        const link = document.createElement("a");
        link.href = url;
        link.download = "nmt-schedule.json";
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);

        showScheduleNotice(
            "Schedule exported",
            ["Saved as nmt-schedule.json. Importing it later replaces your schedule with the downloaded file."],
            "success"
        );
    } catch (error) {
        console.error(error);
        showScheduleNotice("Could not export your schedule", ["Could not reach the server. Please try again."], "error");
    } finally {
        button.disabled = false;
    }
}

// Tells the student what an import did
function showImportReport(report) {
    const lines = [];

    if (report.added.length > 0) {
        lines.push("Now on your schedule: " + report.added.map(section => section.code).join(", "));
    }

    for (const item of report.conflicts) {
        lines.push(`Skipped ${item.code} because it overlaps another class in the file: ${item.reason}`);
    }

    if (report.not_found.length > 0) {
        lines.push("Not found in the course data: " + report.not_found.join(", "));
    }

    if (report.unreadable_entries > 0) {
        lines.push(`${report.unreadable_entries} entry(ies) in the file could not be read.`);
    }

    const added = report.added.length;
    const skipped = report.conflicts.length + report.not_found.length;

    showScheduleNotice(
        `Schedule replaced with ${added} ${added === 1 ? "class" : "classes"}`,
        lines,
        skipped === 0 ? "success" : "warning"
    );
}

// Uploads a schedule file and replaces the student's current schedule
async function importScheduleFile(file) {
    // Importing deletes the current schedule, so student has to agree first
    const current = SCHEDULED_IDS.size;
    if (current > 0 && !window.confirm(`Importing "${file.name}" will delete your current schedule and replace it with the current schedule in the file.\n\nDo you want to continue?`)) {
        return;
    }
    
    const button = document.getElementById("import-schedule");
    button.disabled = true;

    try {
        const formData = new FormData();
        formData.append("file", file);
        formData.append("replace", "yes");

        // No Content-Type header here, the broweser adds the right one for a file uploaded
        const response = await fetch("/api/schedule/import", {method: "POST", body: formData});
        const data = await response.json().catch(() => ({}));

        if (!response.ok || !data.success) {
            showScheduleNotice("Could not import that file", [data.error || "Something went wrong.", "Your schedule was not changed."], "error");
            return;
        }

        await refreshSchedule();
        showImportReport(data);
    } catch (error) {
        console.error(error);
        showScheduleNotice("Could not import that file", ["Could not reach the server. Please try again.", "Your schedule was not changed."], "error");
    } finally {
        button.disabled = false;
    }
}