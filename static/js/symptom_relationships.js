"use strict";

document.addEventListener("DOMContentLoaded", () => {

    const root = document.getElementById(
        "symptom-relationships"
    );

    if (!root) {
        return;
    }

    const kind = root.dataset.kind;

    const apiPath = root.dataset.api;

    const csrfToken = root.dataset.csrf;

    const dialog = document.getElementById(
        "relationship-dialog"
    );

    const viewDialog = document.getElementById(
        "view-dialog"
    );

    const form = document.getElementById(
        "relationship-form"
    );

    const formError = document.getElementById(
        "form-error"
    );

    const pageMessage = document.getElementById(
        "page-message"
    );

    const saveButton = document.getElementById(
        "save-button"
    );

    let editingRecord = null;

    let busy = false;

    const element = (id) => document.getElementById(id);

    const searchVersions = new Map();


    // ============================================
    // API REQUEST
    // ============================================


    async function apiRequest(path = "", options = {}) {

        const response = await fetch(
            `${apiPath}${path}`,
            {
                credentials: "same-origin",
                cache: "no-store",
                ...options,
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrfToken,
                    ...options.headers,
                },
            }
        );

        const data = await response.json().catch(
            () => null
        );

        if (!response.ok) {

            let message = "The request could not be completed.";

            if (typeof data?.detail === "string") {
                message = data.detail;
            }

            else if (Array.isArray(data?.detail)) {

                message = data.detail.map(
                    (item) => item.msg
                ).join("; ");

            }

            throw new Error(message);

        }

        return data;

    }


    // ============================================
    // ENTITY SEARCH
    // ============================================


    async function loadEntityOptions(
        entityKind,
        searchId,
        selectId
    ) {

        const input = element(searchId);
        const query = input.value.trim();
        const version = (searchVersions.get(searchId) || 0) + 1;
        searchVersions.set(searchId, version);

        if (!query) {

            formError.textContent = "Enter a search term.";

            return;

        }

        const select = element(selectId);

        formError.textContent = "";

        select.replaceChildren(
            new Option("Select an entity", "")
        );

        const params = new URLSearchParams({
            kind: entityKind,
            q: query,
        });

        try {

            const items = await apiRequest(
                `/entity-options?${params.toString()}`
            );

            if (searchVersions.get(searchId) !== version ||
                input.value.trim() !== query || select.disabled || !dialog.open) {
                return;
            }

            for (const item of items) {

                const label =
                    `${item.canonical_name} (${item.status})`;

                select.add(
                    new Option(label, item.id)
                );

            }

            if (items.length === 0) {

                formError.textContent =
                    "No matching entities were found.";

            }

        }

        catch (error) {

            if (searchVersions.get(searchId) === version && dialog.open) {
                formError.textContent = error.message;
            }

        }

    }


    for (const [searchId, selectId] of [
        ["symptom-search", "symptom-id"],
        ["target-search", "target-id"],
    ]) {
        element(searchId).addEventListener("input", () => {
            searchVersions.set(searchId, (searchVersions.get(searchId) || 0) + 1);
            element(selectId).replaceChildren(new Option("Select an entity", ""));
            formError.textContent = "";
        });
    }


    element("search-symptom").addEventListener(
        "click",
        () => loadEntityOptions(
            "symptom",
            "symptom-search",
            "symptom-id"
        )
    );


    element("search-target").addEventListener(
        "click",
        () => loadEntityOptions(
            kind,
            "target-search",
            "target-id"
        )
    );


    // ============================================
    // FORM FIELD HELPERS
    // ============================================


    function readValue(id) {

        return element(id).value.trim();

    }


    function optionalValue(id) {

        return readValue(id) || null;

    }


    function fillValue(id, value) {

        const field = element(id);

        if (field) {

            field.value = value ?? "";

        }

    }


    function updateLimitationsRequirement() {

        const type = readValue("relationship-type");

        const requiredTypes = [
            "conditional",
            "not_recommended",
            "avoid",
            "caution",
        ];

        element("limitations").required =
            requiredTypes.includes(type);

    }


    element("relationship-type").addEventListener(
        "change",
        updateLimitationsRequirement
    );


    // ============================================
    // CREATE DIALOG
    // ============================================


    function openCreateDialog() {

        editingRecord = null;

        for (const searchId of ["symptom-search", "target-search"]) {
            searchVersions.set(searchId, (searchVersions.get(searchId) || 0) + 1);
        }

        form.reset();

        formError.textContent = "";

        element("dialog-title").textContent =
            "Create Draft Relationship";

        element("entity-fields").hidden = false;

        element("symptom-id").disabled = false;

        element("target-id").disabled = false;

        element("symptom-id").replaceChildren(
            new Option("Select symptom", "")
        );

        element("target-id").replaceChildren(
            new Option(`Select ${kind}`, "")
        );

        updateLimitationsRequirement();

        dialog.showModal();

    }


    element("create-button").addEventListener(
        "click",
        openCreateDialog
    );


    // ============================================
    // EDIT DIALOG
    // ============================================


    async function openEditDialog(id) {

        const record = await apiRequest(`/${id}`);

        if (record.status !== "draft") {

            throw new Error(
                "Only draft relationships can be edited."
            );

        }

        editingRecord = record;

        form.reset();

        formError.textContent = "";

        element("dialog-title").textContent =
            "Edit Draft Relationship";

        element("entity-fields").hidden = true;

        element("symptom-id").disabled = true;

        element("target-id").disabled = true;

        fillValue(
            "relationship-type",
            record.relationship_type
        );

        fillValue("qualifier", record.qualifier);

        fillValue("applicability", record.applicability);

        fillValue("limitations", record.limitations);

        fillValue(
            "source-reference",
            record.source_reference
        );

        fillValue(
            "evidence-notes",
            record.evidence_notes
        );

        if (kind === "product") {

            fillValue(
                "intended-use",
                record.intended_use
            );

            fillValue("region", record.region);

            fillValue("formulation", record.formulation);

        }

        updateLimitationsRequirement();

        dialog.showModal();

    }


    // ============================================
    // FORM PAYLOAD
    // ============================================


    function buildPayload() {

        const payload = {
            relationship_type: readValue("relationship-type"),
            qualifier: optionalValue("qualifier"),
            applicability: readValue("applicability"),
            limitations: optionalValue("limitations"),
            source_reference: readValue("source-reference"),
            evidence_notes: optionalValue("evidence-notes"),
        };

        if (kind === "product") {

            payload.intended_use = readValue("intended-use");

            payload.region = readValue("region");

            payload.formulation = readValue("formulation");

        }

        if (editingRecord) {

            payload.version = editingRecord.version;

        }

        else {

            payload.symptom_id = readValue("symptom-id");

            payload[`${kind}_id`] = readValue("target-id");

        }

        return payload;

    }


    // ============================================
    // CREATE / UPDATE REQUEST
    // ============================================


    form.addEventListener("submit", async (event) => {

        event.preventDefault();

        if (busy) {
            return;
        }

        busy = true;

        saveButton.disabled = true;

        formError.textContent = "";

        try {

            const payload = buildPayload();

            const path = editingRecord
                ? `/${editingRecord.id}`
                : "";

            const method = editingRecord
                ? "PUT"
                : "POST";

            await apiRequest(
                path,
                {
                    method,
                    body: JSON.stringify(payload),
                }
            );

            window.location.reload();

        }

        catch (error) {

            formError.textContent = error.message;

        }

        finally {

            busy = false;

            saveButton.disabled = false;

        }

    });


    element("cancel-button").addEventListener(
        "click",
        () => {

            if (!busy) {

                dialog.close();

            }

        }
    );


    // ============================================
    // VIEW RELATIONSHIP
    // ============================================


    async function viewRelationship(id) {

        const record = await apiRequest(`/${id}`);

        const details = element("relationship-details");

        details.replaceChildren();

        for (const [key, value] of Object.entries(record)) {

            const label = document.createElement("dt");

            label.textContent = key.replaceAll("_", " ");

            const field = document.createElement("dd");

            field.textContent = value ?? "Not specified";

            details.append(label, field);

        }

        viewDialog.showModal();

    }


    element("close-view").addEventListener(
        "click",
        () => viewDialog.close()
    );


    // ============================================
    // CLINICAL LIFECYCLE
    // ============================================


    async function performAction(
        id,
        action,
        version
    ) {

        const payload = {
            version: Number(version),
        };

        if (action === "approve" || action === "reject") {

            const notes = window.prompt(
                "Enter clinical review notes:"
            );

            if (notes === null) {

                return;

            }

            if (!notes.trim()) {

                throw new Error(
                    "Clinical review notes are required."
                );

            }

            payload.notes = notes.trim();

        }

        if (action === "retire") {

            const confirmed = window.confirm(
                "Retire this relationship?"
            );

            if (!confirmed) {

                return;

            }

            await apiRequest(
                `/${id}?version=${payload.version}`,
                {
                    method: "DELETE",
                }
            );

        }

        else {

            await apiRequest(
                `/${id}/${action}`,
                {
                    method: "POST",
                    body: JSON.stringify(payload),
                }
            );

        }

        window.location.reload();

    }


    // ============================================
    // ACTION EVENT HANDLING
    // ============================================


    root.addEventListener("click", async (event) => {

        const button = event.target.closest(
            "button[data-action]"
        );

        if (!button || busy) {

            return;

        }

        const {
            action,
            id,
            version,
        } = button.dataset;

        busy = true;

        button.disabled = true;

        pageMessage.textContent = "";

        try {

            if (action === "view") {

                await viewRelationship(id);

            }

            else if (action === "edit") {

                await openEditDialog(id);

            }

            else {

                await performAction(
                    id,
                    action,
                    version
                );

            }

        }

        catch (error) {

            pageMessage.textContent = error.message;

        }

        finally {

            busy = false;

            button.disabled = false;

        }

    });


    // ============================================
    // ENABLE JAVASCRIPT ACTIONS
    // ============================================


    element("create-button").disabled = false;

    root.querySelectorAll(
        "button[data-action]"
    ).forEach((button) => {

        button.disabled = false;

    });

});
