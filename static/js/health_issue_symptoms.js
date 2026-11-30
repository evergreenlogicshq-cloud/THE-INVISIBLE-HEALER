"use strict";

(() => {
    const manager = document.getElementById(
        "relationship-manager"
    );

    if (!manager) {
        return;
    }

    const api = manager.dataset.api;
    const csrfToken = manager.dataset.csrfToken;

    const form = document.getElementById(
        "relationship-form"
    );

    const feedback = document.getElementById(
        "relationship-feedback"
    );

    const saveButton = document.getElementById(
        "relationship-save"
    );

    const cancelButton = document.getElementById(
        "relationship-cancel"
    );

    const formTitle = document.getElementById(
        "relationship-form-title"
    );

    const reviewDialog = document.getElementById(
        "relationship-review-dialog"
    );

    const reviewForm = document.getElementById(
        "relationship-review-form"
    );

    const healthSearch = document.getElementById(
        "health-issue-search"
    );

    const symptomSearch = document.getElementById(
        "symptom-search"
    );

    const healthOptions = document.getElementById(
        "health-issue-options"
    );

    const symptomOptions = document.getElementById(
        "symptom-options"
    );

    let pendingReview = null;
    let saving = false;


    // =========================================
    // FEEDBACK
    // =========================================

    function showFeedback(message, isError = false) {
        feedback.textContent = message;
        feedback.hidden = false;

        feedback.setAttribute(
            "role",
            isError ? "alert" : "status"
        );
    }

    function parseError(data) {
        if (typeof data?.detail === "string") {
            return data.detail;
        }

        if (Array.isArray(data?.detail)) {
            return data.detail
                .map(item => item.msg || "Invalid value.")
                .join(" ");
        }

        return "The request could not be completed.";
    }


    // =========================================
    // API REQUEST
    // =========================================

    async function request(
        path,
        method = "GET",
        payload = null,
        signal = undefined
    ) {
        const headers = {
            "Accept": "application/json",
            "X-CSRF-Token": csrfToken,
        };

        const options = {
            method,
            headers,
            credentials: "same-origin",
            cache: "no-store",
            signal,
        };

        if (payload !== null) {
            headers["Content-Type"] = "application/json";
            options.body = JSON.stringify(payload);
        }

        const response = await fetch(path, options);

        let data;

        try {
            data = await response.json();
        } catch {
            throw new Error(
                "Unexpected server response. "
                + "Your session may have expired."
            );
        }

        if (!response.ok) {
            throw new Error(parseError(data));
        }

        return data;
    }


    // =========================================
    // ENTITY AUTOCOMPLETE
    // =========================================

    function configureSearch(input, select, kind) {
        let timeout;
        let controller;

        function resetSearch() {
            clearTimeout(timeout);

            if (controller) {
                controller.abort();
            }

            controller = null;
        }

        input.addEventListener("input", () => {
            resetSearch();

            select.replaceChildren(
                new Option("Select an entity", "")
            );

            const query = input.value.trim();

            if (!query) {
                return;
            }

            timeout = setTimeout(async () => {
                const currentController = new AbortController();

                controller = currentController;

                const params = new URLSearchParams({
                    kind,
                    q: query,
                });

                try {
                    const items = await request(
                        `${api}/entity-options?${params}`,
                        "GET",
                        null,
                        currentController.signal
                    );

                    if (
                        currentController !== controller
                        || input.disabled
                    ) {
                        return;
                    }

                    select.replaceChildren(
                        new Option("Select an entity", "")
                    );

                    for (const item of items) {
                        const label =
                            `${item.canonical_name} `
                            + `(${item.namespace}, ${item.status})`;

                        select.add(
                            new Option(label, item.id)
                        );
                    }

                    if (items.length === 0) {
                        select.replaceChildren(
                            new Option("No matching entities", "")
                        );
                    }

                } catch (error) {
                    if (error.name !== "AbortError") {
                        showFeedback(error.message, true);
                    }
                }
            }, 300);
        });

        return resetSearch;
    }

    const cancelHealthSearch = configureSearch(
        healthSearch,
        healthOptions,
        "health_issue"
    );

    const cancelSymptomSearch = configureSearch(
        symptomSearch,
        symptomOptions,
        "symptom"
    );


    // =========================================
    // FORM MANAGEMENT
    // =========================================

    function field(name) {
        return form.elements.namedItem(name);
    }

    function nullableValue(name) {
        const value = field(name).value.trim();

        return value || null;
    }

    function collectMetadata() {
        return {
            relationship_type: field(
                "relationship_type"
            ).value,

            strength: nullableValue("strength"),
            qualifier: nullableValue("qualifier"),

            applicability: field(
                "applicability"
            ).value.trim(),

            limitations: nullableValue("limitations"),

            source_reference: field(
                "source_reference"
            ).value.trim(),

            evidence_notes: nullableValue(
                "evidence_notes"
            ),
        };
    }

    function setEndpointFieldsDisabled(disabled) {
        healthSearch.disabled = disabled;
        symptomSearch.disabled = disabled;
        healthOptions.disabled = disabled;
        symptomOptions.disabled = disabled;
    }

    function resetForm() {
        cancelHealthSearch();
        cancelSymptomSearch();

        form.reset();

        field("relationship_id").value = "";
        field("version").value = "";

        healthOptions.replaceChildren(
            new Option("Search for a health issue", "")
        );

        symptomOptions.replaceChildren(
            new Option("Search for a symptom", "")
        );

        setEndpointFieldsDisabled(false);

        formTitle.textContent =
            "Create Draft Relationship";

        saveButton.textContent = "Create Draft";
        cancelButton.hidden = true;
    }


    // =========================================
    // CREATE AND UPDATE
    // =========================================

    form.addEventListener("submit", async event => {
        event.preventDefault();

        if (saving || !form.reportValidity()) {
            return;
        }

        const relationshipId = field(
            "relationship_id"
        ).value;

        const payload = collectMetadata();

        let path = api;
        let method = "POST";

        if (relationshipId) {
            path = `${api}/${relationshipId}`;
            method = "PUT";

            payload.version = Number(
                field("version").value
            );

        } else {
            payload.health_issue_id = field(
                "health_issue_id"
            ).value;

            payload.symptom_id = field(
                "symptom_id"
            ).value;
        }

        saving = true;
        saveButton.disabled = true;

        try {
            await request(path, method, payload);

            window.location.reload();

        } catch (error) {
            showFeedback(error.message, true);

            saving = false;
            saveButton.disabled = false;
        }
    });


    // =========================================
    // EDIT DRAFT
    // =========================================

    async function editRelationship(id) {
        const item = await request(`${api}/${id}`);

        if (item.status !== "draft") {
            throw new Error(
                "Only draft relationships can be edited."
            );
        }

        resetForm();

        field("relationship_id").value = item.id;
        field("version").value = item.version;

        healthOptions.replaceChildren(
            new Option(
                item.health_issue_name,
                item.health_issue_id,
                true,
                true
            )
        );

        symptomOptions.replaceChildren(
            new Option(
                item.symptom_name,
                item.symptom_id,
                true,
                true
            )
        );

        healthSearch.value = item.health_issue_name;
        symptomSearch.value = item.symptom_name;

        setEndpointFieldsDisabled(true);

        const fields = [
            "relationship_type",
            "strength",
            "qualifier",
            "applicability",
            "limitations",
            "source_reference",
            "evidence_notes",
        ];

        for (const name of fields) {
            field(name).value = item[name] ?? "";
        }

        formTitle.textContent = "Edit Draft Relationship";
        saveButton.textContent = "Save Changes";
        cancelButton.hidden = false;

        formTitle.scrollIntoView({
            behavior: "smooth",
            block: "start",
        });
    }

    cancelButton.addEventListener("click", resetForm);


    // =========================================
    // REVIEW DIALOG
    // =========================================

    function openReview(action, id, version) {
        pendingReview = {
            action,
            id,
            version,
        };

        reviewForm.reset();

        const notes = reviewForm.elements.namedItem(
            "notes"
        );

        notes.required = (
            action === "approve"
            || action === "reject"
        );

        const descriptions = {
            submit:
                "Submit this draft for clinical review.",

            approve:
                "Confirm that the association, applicability "
                + "and evidence source have been reviewed. "
                + "Approval does not establish a diagnosis.",

            reject:
                "Return this association to draft status.",

            retire:
                "Retire this association. It will be excluded "
                + "from approved relationship lookup.",
        };

        document.getElementById(
            "relationship-review-title"
        ).textContent =
            action.charAt(0).toUpperCase()
            + action.slice(1)
            + " Relationship";

        document.getElementById(
            "relationship-review-description"
        ).textContent = descriptions[action];

        reviewDialog.showModal();
    }

    manager.addEventListener("click", async event => {
        const button = event.target.closest(
            "button[data-action]"
        );

        if (!button || !manager.contains(button)) {
            return;
        }

        const action = button.dataset.action;
        const id = button.dataset.id;
        const version = Number(button.dataset.version);

        try {
            if (action === "edit") {
                await editRelationship(id);

            } else {
                openReview(action, id, version);
            }

        } catch (error) {
            showFeedback(error.message, true);
        }
    });

    reviewForm.addEventListener("submit", async event => {
        event.preventDefault();

        if (!pendingReview || !reviewForm.reportValidity()) {
            return;
        }

        const submitButton = reviewForm.querySelector(
            'button[type="submit"]'
        );

        submitButton.disabled = true;

        const { action, id, version } = pendingReview;

        const notes = reviewForm.elements.namedItem(
            "notes"
        ).value.trim();

        try {
            await request(
                `${api}/${id}/${action}`,
                "POST",
                {
                    version,
                    notes: notes || null,
                }
            );

            reviewDialog.close();

            window.location.reload();

        } catch (error) {
            reviewDialog.close();

            showFeedback(error.message, true);

        } finally {
            submitButton.disabled = false;
            pendingReview = null;
        }
    });

    document.getElementById(
        "relationship-review-cancel"
    ).addEventListener("click", () => {
        reviewDialog.close();
        pendingReview = null;
    });

    // Only enable writes after initialization.
    saveButton.disabled = false;

})();