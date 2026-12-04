"use strict";

/*
 * Phase 16 - Product formulation management.
 *
 * All validation and authorization remain server-side.
 * Decimal amounts are transmitted as strings.
 */

document.addEventListener("DOMContentLoaded", () => {

    const root = document.getElementById(
        "formulation-manager"
    );

    if (!root) {
        return;
    }

    const productId = root.dataset.productId;
    const csrfToken = root.dataset.csrfToken;

    const apiPath =
        `/api/admin/products/${productId}/ingredients`;

    const history = document.getElementById(
        "formulation-history"
    );

    const editor = document.getElementById(
        "formulation-editor"
    );

    const form = document.getElementById(
        "formulation-form"
    );

    const feedback = document.getElementById(
        "formulation-feedback"
    );

    const rows = document.getElementById(
        "formulation-ingredients"
    );

    const options = document.getElementById(
        "ingredient-options"
    );

    const searchInput = document.getElementById(
        "ingredient-search"
    );

    const newButton = document.getElementById(
        "new-formulation"
    );

    const saveButton = document.getElementById(
        "save-formulation"
    );

    const searchPanel = document.getElementById(
        "ingredient-search-panel"
    );

    const rowTemplate = document.getElementById(
        "ingredient-row-template"
    );

    let formulations = [];
    let selectedFormulation = null;
    let editorMode = "create";
    let busy = false;


    // ============================================
    // API REQUESTS
    // ============================================

    async function request(path, method = "GET", data = null) {

        const headers = {
            "Accept": "application/json"
        };

        if (method !== "GET") {
            headers["X-CSRF-Token"] = csrfToken;
        }

        const config = {
            method,
            headers,
            credentials: "same-origin",
            cache: "no-store"
        };

        if (data !== null) {
            headers["Content-Type"] = "application/json";
            config.body = JSON.stringify(data);
        }

        const response = await fetch(path, config);

        if (response.status === 204) {
            return null;
        }

        let result;

        try {
            result = await response.json();
        } catch {
            throw new Error(
                `Unexpected server response (${response.status}).`
            );
        }

        if (!response.ok) {

            let message = "Operation failed.";

            if (Array.isArray(result.detail)) {
                message = result.detail
                    .map(item => item.msg || "Invalid value")
                    .join("; ");
            } else if (typeof result.detail === "string") {
                message = result.detail;
            }

            throw new Error(message);
        }

        return result;
    }


    // ============================================
    // FEEDBACK
    // ============================================

    function showFeedback(message, isError = false) {

        feedback.hidden = false;
        feedback.textContent = message;

        feedback.className = isError
            ? "formulation-feedback-error"
            : "formulation-feedback-success";
    }


    // ============================================
    // SAFE DOM ELEMENT CREATION
    // ============================================

    function makeButton(label, callback) {

        const button = document.createElement("button");

        button.type = "button";
        button.className = "catalog-button";
        button.textContent = label;

        button.addEventListener("click", () => {
            execute(callback);
        });

        return button;
    }

    async function execute(callback) {

        if (busy) {
            return;
        }

        busy = true;

        try {
            await callback();
        } catch (error) {
            showFeedback(error.message, true);
        } finally {
            busy = false;
        }
    }


    // ============================================
    // LOAD FORMULATION HISTORY
    // ============================================

    async function loadFormulations() {

        formulations = await request(apiPath);

        history.replaceChildren();

        const latest = formulations[0] || null;

        newButton.disabled = Boolean(
            latest && latest.status !== "approved"
        );

        newButton.textContent = latest
            ? "Create New Formulation Version"
            : "Create Formulation Version";

        if (formulations.length === 0) {

            const empty = document.createElement("p");

            empty.textContent =
                "No formulation versions have been created.";

            history.appendChild(empty);

            return;
        }

        formulations.forEach(item => {

            const card = document.createElement("article");

            card.className = "formulation-history-card";

            const title = document.createElement("h3");

            title.textContent =
                `Version ${item.version} — ${item.status}`;

            const description = document.createElement("p");

            description.textContent =
                `${item.serving_amount} ${item.serving_unit}` +
                ` | ${item.serving_basis}` +
                ` | ${item.ingredients.length} ingredient(s)`;

            card.append(title, description);

            if (item.review_notes) {

                const notes = document.createElement("p");

                notes.textContent =
                    `Review notes: ${item.review_notes}`;

                card.appendChild(notes);
            }

            const actions = document.createElement("div");

            actions.className = "formulation-actions";

            actions.appendChild(
                makeButton(
                    item.status === "draft" ? "Edit" : "View",
                    () => openEditor(item, "edit")
                )
            );

            if (item.status === "draft") {

                actions.appendChild(
                    makeButton(
                        "Submit",
                        () => lifecycle(item, "submit")
                    )
                );

                if (!item.reviewed_by) {

                    actions.appendChild(
                        makeButton(
                            "Delete Draft",
                            () => deleteDraft(item)
                        )
                    );
                }

            } else if (item.status === "in_review") {

                actions.appendChild(
                    makeButton(
                        "Approve",
                        () => lifecycle(item, "approve")
                    )
                );

                actions.appendChild(
                    makeButton(
                        "Reject",
                        () => lifecycle(item, "reject")
                    )
                );

            } else {

                const locked = document.createElement("span");

                locked.textContent = "Immutable approved version";

                locked.className =
                    "formulation-approved-label";

                actions.appendChild(locked);
            }

            card.appendChild(actions);

            history.appendChild(card);
        });
    }


    // ============================================
    // INGREDIENT ROWS
    // ============================================

    function addIngredientRow(item) {

        const duplicate = Array.from(rows.children)
            .some(row =>
                row.dataset.ingredientId === item.ingredient_id
            );

        if (duplicate) {
            throw new Error(
                "This ingredient is already in the formulation."
            );
        }

        const row = rowTemplate.content
            .firstElementChild
            .cloneNode(true);

        row.dataset.ingredientId = item.ingredient_id;

        row.querySelector(
            '[data-field="ingredient_name"]'
        ).textContent = item.ingredient_name;

        row.querySelector('[name="amount"]').value =
            item.amount ?? "";

        row.querySelector('[name="unit"]').value =
            item.unit ?? "";

        row.querySelector('[name="ingredient_role"]').value =
            item.ingredient_role || "unspecified";

        row.querySelector('[name="preparation"]').value =
            item.preparation ?? "";

        row.querySelector('[name="notes"]').value =
            item.notes ?? "";

        row.querySelector('[data-action="remove"]')
            .addEventListener("click", () => {
                row.remove();
            });

        rows.appendChild(row);
    }


    // ============================================
    // INGREDIENT SEARCH
    // ============================================

    async function searchIngredients() {

        const query = new URLSearchParams({
            q: searchInput.value.trim(),
            limit: "100"
        });

        const result = await request(
            `${apiPath}/options?${query}`
        );

        options.replaceChildren();

        const placeholder = document.createElement("option");

        placeholder.value = "";
        placeholder.textContent =
            "Select an ingredient";

        options.appendChild(placeholder);

        result.forEach(item => {

            const option = document.createElement("option");

            option.value = item.id;

            option.textContent =
                `${item.canonical_name} (${item.status})`;

            option.dataset.ingredientName =
                item.canonical_name;

            options.appendChild(option);
        });
    }


    // ============================================
    // FORMULATION EDITOR
    // ============================================

    function openEditor(item = null, mode = "create") {

        selectedFormulation = item;
        editorMode = mode;

        form.reset();
        rows.replaceChildren();

        const isReadOnly =
            mode === "edit" &&
            item &&
            item.status !== "draft";

        document.getElementById(
            "formulation-editor-title"
        ).textContent = mode === "create"
            ? "Create Formulation Draft"
            : `Formulation Version ${item.version}`;

        form.elements.serving_amount.value =
            item?.serving_amount ?? "1";

        form.elements.serving_unit.value =
            item?.serving_unit ?? "capsule";

        form.elements.serving_basis.value =
            item?.serving_basis ?? "Per capsule";

        form.elements.source_reference.value =
            item?.source_reference ?? "";

        form.elements.notes.value =
            item?.notes ?? "";

        if (item) {
            item.ingredients.forEach(addIngredientRow);
        }

        form.querySelectorAll("input, textarea, select")
            .forEach(element => {
                element.disabled = Boolean(isReadOnly);
            });

        rows.querySelectorAll('[data-action="remove"]')
            .forEach(button => {
                button.hidden = Boolean(isReadOnly);
            });

        saveButton.hidden = Boolean(isReadOnly);
        searchPanel.hidden = Boolean(isReadOnly);

        editor.hidden = false;

        editor.scrollIntoView({
            behavior: "smooth",
            block: "start"
        });
    }


    // ============================================
    // COLLECT DECIMAL-SAFE PAYLOAD
    // ============================================

    function collectIngredients() {

        return Array.from(rows.children).map(row => {

            const read = field =>
                row.querySelector(`[name="${field}"]`)
                    .value.trim();

            const amount = read("amount");
            const unit = read("unit");

            if (Boolean(amount) !== Boolean(unit)) {
                throw new Error(
                    "Ingredient amount and unit must be supplied together."
                );
            }

            return {
                ingredient_id: row.dataset.ingredientId,
                amount: amount || null,
                unit: unit || null,
                ingredient_role: read("ingredient_role"),
                preparation: read("preparation") || null,
                notes: read("notes") || null
            };
        });
    }

    function collectFormulation() {

        return {
            serving_amount:
                form.elements.serving_amount.value.trim(),

            serving_unit:
                form.elements.serving_unit.value,

            serving_basis:
                form.elements.serving_basis.value.trim(),

            source_reference:
                form.elements.source_reference.value.trim(),

            notes:
                form.elements.notes.value.trim() || null,

            ingredients: collectIngredients()
        };
    }


    // ============================================
    // SAVE FORMULATION
    // ============================================

    async function saveFormulation() {

        const data = collectFormulation();

        if (editorMode === "create") {

            data.supersedes_id =
                selectedFormulation?.id ?? null;

            await request(
                apiPath,
                "POST",
                data
            );

        } else {

            data.revision =
                selectedFormulation.revision;

            await request(
                `${apiPath}/${selectedFormulation.id}`,
                "PUT",
                data
            );
        }

        editor.hidden = true;

        showFeedback(
            "Formulation draft saved successfully."
        );

        await loadFormulations();
    }


    // ============================================
    // LIFECYCLE ACTIONS
    // ============================================

    async function lifecycle(item, action) {

        let notes = null;

        if (action === "approve") {

            const confirmed = window.confirm(
                `Approve formulation version ${item.version}? ` +
                "Approved content cannot be edited."
            );

            if (!confirmed) {
                return;
            }

            notes = window.prompt(
                "Enter optional approval notes:",
                ""
            );

            if (notes === null) {
                return;
            }
        }

        if (action === "reject") {

            notes = window.prompt(
                "Enter the reason for rejection:"
            );

            if (!notes?.trim()) {
                return;
            }
        }

        if (action === "submit") {

            if (!window.confirm(
                "Submit this formulation for review?"
            )) {
                return;
            }
        }

        await request(
            `${apiPath}/${item.id}/${action}`,
            "POST",
            {
                revision: item.revision,
                notes: notes?.trim() || null
            }
        );

        editor.hidden = true;

        showFeedback(
            `Formulation action completed: ${action}.`
        );

        await loadFormulations();
    }

    async function deleteDraft(item) {

        if (!window.confirm(
            `Delete draft version ${item.version}?`
        )) {
            return;
        }

        await request(
            `${apiPath}/${item.id}?revision=${item.revision}`,
            "DELETE"
        );

        editor.hidden = true;

        showFeedback("Draft deleted successfully.");

        await loadFormulations();
    }


    // ============================================
    // EVENT LISTENERS
    // ============================================

    newButton.addEventListener("click", () => {

        const latest = formulations[0] || null;

        openEditor(
            latest,
            "create"
        );
    });

    document.getElementById(
        "ingredient-search-button"
    ).addEventListener("click", () => {

        execute(searchIngredients);
    });

    document.getElementById(
        "add-formulation-ingredient"
    ).addEventListener("click", () => {

        execute(() => {

            const option =
                options.options[options.selectedIndex];

            if (!option || !option.value) {
                throw new Error(
                    "Select an ingredient first."
                );
            }

            addIngredientRow({
                ingredient_id: option.value,
                ingredient_name:
                    option.dataset.ingredientName,
                amount: null,
                unit: null,
                ingredient_role: "unspecified"
            });
        });
    });

    form.addEventListener("submit", event => {

        event.preventDefault();

        execute(saveFormulation);
    });

    document.getElementById(
        "close-formulation"
    ).addEventListener("click", () => {

        editor.hidden = true;
    });

    execute(loadFormulations);

});