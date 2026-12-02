(() => {
        "use strict";

        const config = document.getElementById("relationship-config");

        const api = config.dataset.api;
        const csrf = config.dataset.csrf;

        const dialog = document.getElementById("relationship-dialog");
        const form = document.getElementById("relationship-form");

        const detailsDialog = document.getElementById("details-dialog");
        const detailsContent = document.getElementById("details-content");

        const reviewDialog = document.getElementById("review-dialog");
        const reviewForm = document.getElementById("review-form");

        const formMessage = document.getElementById("form-message");
        const pageMessage = document.getElementById("page-message");
        const reviewMessage = document.getElementById("review-message");

        let currentRecord = null;
        let reviewRecord = null;
        let saving = false;
        let reviewing = false;

        async function request(path = "", options = {}) {
            const response = await fetch(`${api}${path}`, {
                ...options,
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrf,
                    ...options.headers,
                },
            });

            const result = await response.json().catch(() => null);

            if (!response.ok) {
                const detail = result?.detail;

                const message = Array.isArray(detail)
                    ? detail.map(item => item.msg).join("; ")
                    : typeof detail === "string"
                        ? detail
                        : `Request failed (${response.status}).`;

                throw new Error(message);
            }

            return result;
        }

        function setupSearch(inputId, selectId, kind) {
            const input = document.getElementById(inputId);
            const select = document.getElementById(selectId);

            let timer;
            let controller;

            input.addEventListener("input", () => {
                clearTimeout(timer);

                if (controller) {
                    controller.abort();
                }

                const query = input.value.trim();

                select.replaceChildren(
                    new Option("Select an entity", "")
                );

                if (!query) {
                    return;
                }

                timer = setTimeout(async () => {
                    controller = new AbortController();

                    try {
                        const params = new URLSearchParams({
                            kind,
                            q: query,
                        });

                        const items = await request(
                            `/entity-options?${params}`,
                            { signal: controller.signal }
                        );

                        if (input.value.trim() !== query) {
                            return;
                        }

                        select.replaceChildren(
                            new Option("Select an entity", "")
                        );

                        items.forEach(item => {
                            select.add(
                                new Option(
                                    `${item.canonical_name} (${item.status})`,
                                    item.id
                                )
                            );
                        });

                    } catch (error) {
                        if (error.name !== "AbortError") {
                            formMessage.textContent = error.message;
                        }
                    }
                }, 300);
            });
        }

        setupSearch(
            "health-issue-search",
            "health-issue-id",
            "health_issue"
        );

        setupSearch(
            "remedy-search",
            "remedy-id",
            "remedy"
        );

        function updateLimitationsRequirement() {
            const type = form.elements.relationship_type.value;

            form.elements.limitations.required =
                type === "avoid" || type === "caution";
        }

        form.elements.relationship_type.addEventListener(
            "change",
            updateLimitationsRequirement
        );

        function openCreate() {
            currentRecord = null;

            form.reset();
            formMessage.textContent = "";

            document.getElementById("dialog-title").textContent =
                "Add Relationship";

            document.getElementById("entity-fields").hidden = false;

            form.elements.health_issue_id.disabled = false;
            form.elements.remedy_id.disabled = false;

            form.elements.health_issue_id.replaceChildren(
                new Option("Select Health Issue", "")
            );

            form.elements.remedy_id.replaceChildren(
                new Option("Select Remedy", "")
            );

            updateLimitationsRequirement();

            dialog.showModal();
        }

        async function openEdit(id) {
            const record = await request(`/${id}`);

            currentRecord = record;

            form.reset();
            formMessage.textContent = "";

            document.getElementById("dialog-title").textContent =
                "Edit Relationship";

            document.getElementById("entity-fields").hidden = true;

            form.elements.health_issue_id.disabled = true;
            form.elements.remedy_id.disabled = true;

            form.elements.relationship_type.value =
                record.relationship_type;

            form.elements.applicability.value =
                record.applicability || "";

            form.elements.limitations.value =
                record.limitations || "";

            form.elements.source_reference.value =
                record.source_reference || "";

            form.elements.evidence_notes.value =
                record.evidence_notes || "";

            updateLimitationsRequirement();

            dialog.showModal();
        }

        form.addEventListener("submit", async event => {
            event.preventDefault();

            if (saving) {
                return;
            }

            saving = true;

            const button = document.getElementById("save-button");

            button.disabled = true;
            formMessage.textContent = "";

            const payload = {
                relationship_type:
                    form.elements.relationship_type.value,

                applicability:
                    form.elements.applicability.value.trim(),

                limitations:
                    form.elements.limitations.value.trim() || null,

                source_reference:
                    form.elements.source_reference.value.trim(),

                evidence_notes:
                    form.elements.evidence_notes.value.trim() || null,
            };

            try {
                if (currentRecord) {
                    payload.version = currentRecord.version;

                    await request(`/${currentRecord.id}`, {
                        method: "PUT",
                        body: JSON.stringify(payload),
                    });

                } else {
                    payload.health_issue_id =
                        form.elements.health_issue_id.value;

                    payload.remedy_id =
                        form.elements.remedy_id.value;

                    await request("", {
                        method: "POST",
                        body: JSON.stringify(payload),
                    });
                }

                window.location.reload();

            } catch (error) {
                formMessage.textContent = error.message;

            } finally {
                saving = false;
                button.disabled = false;
            }
        });

        function appendDetail(container, title, value) {
            const group = document.createElement("p");
            const label = document.createElement("strong");

            label.textContent = `${title}: `;

            group.append(
                label,
                document.createTextNode(value ?? "Not specified")
            );

            container.append(group);
        }

        async function openDetails(id) {
            const item = await request(`/${id}`);

            detailsContent.replaceChildren();

            const fields = [
                ["Health Issue", item.health_issue_name],
                ["Remedy", item.remedy_name],
                ["Relationship", item.relationship_type],
                ["Applicability", item.applicability],
                ["Limitations", item.limitations],
                ["Evidence Source", item.source_reference],
                ["Evidence Notes", item.evidence_notes],
                ["Status", item.status],
                ["Version", String(item.version)],
                ["Review Notes", item.review_notes],
            ];

            fields.forEach(([title, value]) => {
                appendDetail(detailsContent, title, value);
            });

            document.getElementById("details-title").textContent =
                "Relationship Details";

            detailsDialog.showModal();
        }

        function renderConflicts(container, conflicts) {
            container.replaceChildren();

            if (!conflicts.length) {
                appendDetail(
                    container,
                    "Conflict Check",
                    "No direct contradictory relationship found."
                );

                return;
            }

            const warning = document.createElement("p");

            warning.textContent =
                "Potentially contradictory clinical claims found.";

            warning.setAttribute("role", "alert");

            container.append(warning);

            conflicts.forEach(item => {
                appendDetail(
                    container,
                    "Conflicting Relationship",
                    `${item.relationship_type} (${item.status})`
                );

                appendDetail(
                    container,
                    "Relationship ID",
                    item.id
                );

                appendDetail(
                    container,
                    "Applicability",
                    item.applicability
                );

                appendDetail(
                    container,
                    "Limitations",
                    item.limitations
                );

                container.append(document.createElement("hr"));
            });
        }

        async function openConflicts(id) {
            const conflicts = await request(`/${id}/conflicts`);

            document.getElementById("details-title").textContent =
                "Clinical Relationship Conflicts";

            renderConflicts(detailsContent, conflicts);

            detailsDialog.showModal();
        }

        async function openReview(id, action, version) {
            reviewRecord = {
                id,
                action,
                version: Number(version),
            };

            reviewForm.reset();
            reviewMessage.textContent = "";

            const notes = document.getElementById("review-notes");

            notes.required =
                action === "approve" || action === "reject";

            document.getElementById("review-title").textContent =
                `${action.charAt(0).toUpperCase()}${action.slice(1)} Relationship`;

            const conflictsContainer =
                document.getElementById("review-conflicts");

            conflictsContainer.replaceChildren();

            if (action === "submit" || action === "approve") {
                const conflicts = await request(`/${id}/conflicts`);

                renderConflicts(
                    conflictsContainer,
                    conflicts
                );
            }

            reviewDialog.showModal();
        }

        reviewForm.addEventListener("submit", async event => {
            event.preventDefault();

            if (!reviewRecord || reviewing) {
                return;
            }

            reviewing = true;

            const button = reviewForm.querySelector(
                'button[type="submit"]'
            );

            button.disabled = true;
            reviewMessage.textContent = "";

            try {
                const { id, action, version } = reviewRecord;

                await request(`/${id}/${action}`, {
                    method: "POST",
                    body: JSON.stringify({
                        version,
                        notes:
                            document.getElementById(
                                "review-notes"
                            ).value.trim() || null,
                    }),
                });

                window.location.reload();

            } catch (error) {
                reviewMessage.textContent = error.message;

            } finally {
                reviewing = false;
                button.disabled = false;
            }
        });

        document.getElementById("remedy-relationships").addEventListener("click", async event => {
            const button = event.target.closest("[data-action]");

            if (!button) {
                return;
            }

            const { action, id, version } = button.dataset;

            button.disabled = true;
            pageMessage.textContent = "";

            try {
                if (action === "view") {
                    await openDetails(id);

                } else if (action === "edit") {
                    await openEdit(id);

                } else if (action === "conflicts") {
                    await openConflicts(id);

                } else {
                    await openReview(id, action, version);
                }

            } catch (error) {
                pageMessage.textContent = error.message;

            } finally {
                button.disabled = false;
            }
        });

        document.getElementById("create-button").addEventListener(
            "click",
            openCreate
        );

        document.getElementById("close-form").addEventListener(
            "click",
            () => dialog.close()
        );

        document.getElementById("close-details").addEventListener(
            "click",
            () => detailsDialog.close()
        );

        document.getElementById("close-review").addEventListener(
            "click",
            () => reviewDialog.close()
        );
        document.getElementById("create-button").disabled = false;
        document.querySelectorAll("#remedy-relationships [data-action]").forEach(button => { button.disabled = false; });
    })();
