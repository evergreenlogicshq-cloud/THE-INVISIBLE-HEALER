/**
 * Phase 13 - Health issue product relationship management.
 */

"use strict";

document.addEventListener("DOMContentLoaded", () => {

    const root = document.getElementById(
        "product-relationships"
    );

    if (!root) {
        return;
    }

    const api = root.dataset.api;
    const csrfToken = root.dataset.csrf;

    const form = document.getElementById(
        "relationship-form"
    );

    const message = document.getElementById(
        "relationship-message"
    );

    const formTitle = document.getElementById(
        "form-title"
    );

    const saveButton = document.getElementById(
        "save-relationship"
    );

    const cancelButton = document.getElementById(
        "cancel-edit"
    );

    const endpointSection = document.getElementById(
        "relationship-endpoints"
    );

    const healthIssueOptions = document.getElementById(
        "health-issue-options"
    );

    const productOptions = document.getElementById(
        "product-options"
    );

    const relationshipType = document.getElementById(
        "relationship-type"
    );

    const limitations = document.getElementById(
        "limitations"
    );

    let busy = false;


    // ============================================
    // FEEDBACK
    // ============================================

    function showMessage(text, isError = false) {

        message.textContent = text;

        message.setAttribute(
            "role",
            isError ? "alert" : "status"
        );
    }


    // ============================================
    // API REQUEST
    // ============================================

    async function request(url, options = {}) {

        const response = await fetch(url, {
            ...options,

            credentials: "same-origin",

            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken,
                ...options.headers,
            },
        });

        let data;

        try {
            data = await response.json();
        } catch {
            data = null;
        }

        if (!response.ok) {

            if (Array.isArray(data?.detail)) {

                throw new Error(
                    data.detail
                        .map((item) => item.msg)
                        .join("; ")
                );
            }

            throw new Error(
                typeof data?.detail === "string"
                    ? data.detail
                    : `Request failed (${response.status}).`
            );
        }

        return data;
    }


    // ============================================
    // RELATIONSHIP TYPE VALIDATION
    // ============================================

    function updateLimitationsRequirement() {

        limitations.required = (
            relationshipType.value === "conditional"
            || relationshipType.value === "not_recommended"
        );
    }

    relationshipType.addEventListener(
        "change",
        updateLimitationsRequirement
    );


    // ============================================
    // ENTITY AUTOCOMPLETE
    // ============================================

    function bindEntitySearch(
        searchId,
        selectId,
        kind
    ) {

        const input = document.getElementById(
            searchId
        );

        const select = document.getElementById(
            selectId
        );

        let timer;
        let searchVersion = 0;

        input.addEventListener("input", () => {

            clearTimeout(timer);

            const currentVersion = ++searchVersion;

            const query = input.value.trim();

            select.replaceChildren(
                new Option("Select an entity", "")
            );

            if (!query) {
                return;
            }

            timer = setTimeout(async () => {

                try {

                    const params = new URLSearchParams({
                        kind: kind,
                        q: query,
                    });

                    const results = await request(
                        `${api}/entity-options?${params}`
                    );

                    if (
                        currentVersion !== searchVersion
                        || select.disabled
                    ) {
                        return;
                    }

                    select.replaceChildren(
                        new Option("Select an entity", "")
                    );

                    for (const item of results) {

                        const label = (
                            `${item.canonical_name} `
                            + `(${item.status})`
                        );

                        select.add(
                            new Option(label, item.id)
                        );
                    }

                    if (results.length === 0) {

                        showMessage(
                            "No matching entities found."
                        );
                    }

                } catch (error) {

                    if (
                        currentVersion === searchVersion
                    ) {

                        showMessage(
                            error.message,
                            true
                        );
                    }
                }

            }, 250);
        });
    }

    bindEntitySearch(
        "health-issue-search",
        "health-issue-options",
        "health_issue"
    );

    bindEntitySearch(
        "product-search",
        "product-options",
        "product"
    );


    // ============================================
    // CREATE / UPDATE PAYLOAD
    // ============================================

    function buildPayload() {

        const fields = new FormData(form);

        const optionalText = (name) => {

            const value = String(
                fields.get(name) || ""
            ).trim();

            return value || null;
        };

        const payload = {

            relationship_type: fields.get(
                "relationship_type"
            ),

            intended_use: String(
                fields.get("intended_use") || ""
            ).trim(),

            region: String(
                fields.get("region") || ""
            ).trim(),

            formulation: String(
                fields.get("formulation") || ""
            ).trim(),

            applicability: String(
                fields.get("applicability") || ""
            ).trim(),

            limitations: optionalText(
                "limitations"
            ),

            source_reference: String(
                fields.get("source_reference") || ""
            ).trim(),

            evidence_notes: optionalText(
                "evidence_notes"
            ),
        };

        if (fields.get("relationship_id")) {

            payload.version = Number(
                fields.get("version")
            );

        } else {

            payload.health_issue_id = fields.get(
                "health_issue_id"
            );

            payload.product_id = fields.get(
                "product_id"
            );
        }

        return payload;
    }


    // ============================================
    // SAVE RELATIONSHIP
    // ============================================

    form.addEventListener("submit", async (event) => {

        event.preventDefault();

        if (busy || !form.reportValidity()) {
            return;
        }

        busy = true;
        saveButton.disabled = true;

        const relationshipId = (
            form.elements.relationship_id.value
        );

        try {

            await request(
                relationshipId
                    ? `${api}/${relationshipId}`
                    : api,
                {
                    method: relationshipId
                        ? "PUT"
                        : "POST",

                    body: JSON.stringify(
                        buildPayload()
                    ),
                }
            );

            window.location.reload();

        } catch (error) {

            showMessage(
                error.message,
                true
            );

        } finally {

            busy = false;
            saveButton.disabled = false;
        }
    });


    // ============================================
    // EDIT RELATIONSHIP
    // ============================================

    async function editRelationship(id) {

        const data = await request(
            `${api}/${id}`
        );

        if (data.status !== "draft") {

            throw new Error(
                "Only draft relationships can be edited."
            );
        }

        form.elements.relationship_id.value = data.id;

        form.elements.version.value = data.version;

        const editableFields = [
            "relationship_type",
            "intended_use",
            "region",
            "formulation",
            "applicability",
            "limitations",
            "source_reference",
            "evidence_notes",
        ];

        for (const field of editableFields) {

            form.elements[field].value = (
                data[field] || ""
            );
        }

        endpointSection.hidden = true;

        healthIssueOptions.disabled = true;

        productOptions.disabled = true;

        cancelButton.hidden = false;

        formTitle.textContent = (
            `Edit: ${data.health_issue_name} `
            + `→ ${data.product_name}`
        );

        saveButton.textContent = "Save Changes";

        updateLimitationsRequirement();

        formTitle.scrollIntoView({
            behavior: "smooth",
        });

        relationshipType.focus();
    }


    // ============================================
    // RESET FORM
    // ============================================

    cancelButton.addEventListener("click", () => {

        form.reset();

        form.elements.relationship_id.value = "";

        form.elements.version.value = "";

        endpointSection.hidden = false;

        healthIssueOptions.disabled = false;

        productOptions.disabled = false;

        cancelButton.hidden = true;

        formTitle.textContent = (
            "Create Draft Relationship"
        );

        saveButton.textContent = (
            "Create Draft Relationship"
        );

        updateLimitationsRequirement();
    });


    // ============================================
    // REVIEW ACTIONS
    // ============================================

    async function performAction(
        id,
        version,
        action
    ) {

        const payload = {
            version: Number(version),
        };

        if (
            action === "approve"
            || action === "reject"
        ) {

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
        }

        await request(
            `${api}/${id}/${action}`,
            {
                method: "POST",
                body: JSON.stringify(payload),
            }
        );

        window.location.reload();
    }


    // ============================================
    // RECORD ACTION LISTENER
    // ============================================

    root.addEventListener("click", async (event) => {

        const button = event.target.closest(
            "button[data-action]"
        );

        if (!button || busy) {
            return;
        }

        busy = true;

        button.disabled = true;

        const id = button.dataset.id;

        const action = button.dataset.action;

        const version = button.dataset.version;

        try {

            if (action === "edit") {

                await editRelationship(id);

            } else {

                await performAction(
                    id,
                    version,
                    action
                );
            }

        } catch (error) {

            showMessage(
                error.message,
                true
            );

        } finally {

            busy = false;

            button.disabled = false;
        }
    });

    updateLimitationsRequirement();
    saveButton.disabled = false;
    root.querySelectorAll("button[data-action]").forEach((button) => {
        button.disabled = false;
    });

});
