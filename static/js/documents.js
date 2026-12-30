(() => {
    "use strict";

    const root = document.getElementById(
        "document-manager"
    );

    if (!root) return;

    const byId = (id) => document.getElementById(id);

    const form = byId("document-form");
    const list = byId("document-list");
    const history = byId("document-history");
    const feedback = byId("document-feedback");
    const save = byId("document-save");
    const archive = byId("document-archive");
    const prev = byId("document-prev");
    const next = byId("document-next");

    const base = "/api/admin/documents";
    const pageSize = 50;

    let current = null;
    let offset = 0;
    let busy = false;
    let hasNext = false;

    const fields = [
        "title",
        "author",
        "publisher",
        "edition",
        "jurisdiction",
        "effective_date",
        "review_date",
        "source_reference"
    ];

    // ========================================
    // SECURE API CLIENT
    // ========================================

    async function api(
        path = "",
        method = "GET",
        payload = undefined
    ) {

        const response = await fetch(base + path, {
            method,

            credentials: "same-origin",

            cache: "no-store",

            headers: {
                "Accept": "application/json",
                "Content-Type": "application/json",
                "X-CSRF-Token": root.dataset.csrfToken
            },

            body: payload === undefined
                ? undefined
                : JSON.stringify(payload)
        });

        if (response.status === 204) {
            return null;
        }

        const data = await response.json().catch(() => null);

        if (!response.ok) {

            const detail = data?.error?.message || data?.detail;
            const message = Array.isArray(detail)
                ? detail.map((item) => item.msg || "Invalid value.").join("; ")
                : typeof detail === "string" ? detail : "Request failed.";
            throw new Error(message);
        }

        return data;
    }


    // ========================================
    // RENDER DOCUMENT DETAILS
    // ========================================

    function render(record) {

        current = record;

        form.reset();

        history.replaceChildren();

        const head = record?.versions[0];

        const editable =
            !record
            || (
                record.status === "active"
                && head?.status === "draft"
            );

        for (const field of fields) {

            form.elements[field].value =
                head?.[field] ?? "";

            form.elements[field].disabled =
                !editable;
        }

        byId("document-form-title").textContent =
            record
                ? record.title + " (" + record.status + ")"
                : "New document";

        save.textContent = record
            ? "Create new version"
            : "Save document";

        save.disabled = !editable;

        archive.hidden = !record || !editable;

        archive.style.display =
            archive.hidden ? "none" : "";

        // Render immutable version history.

        for (const version of record?.versions ?? []) {

            const details =
                document.createElement("details");

            const summary =
                document.createElement("summary");

            summary.textContent =
                "Version "
                + version.version
                + " — "
                + version.status;

            details.append(summary);

            for (const field of [
                "id",
                "supersedes_id",
                ...fields,
                "created_at"
            ]) {

                const paragraph =
                    document.createElement("p");

                paragraph.textContent =
                    field.replaceAll("_", " ")
                    + ": "
                    + (
                        version[field]
                        ?? "Not specified"
                    );

                details.append(paragraph);
            }

            history.append(details);
        }
    }


    // ========================================
    // DOCUMENT LIST AND SEARCH
    // ========================================

    async function refresh() {

        const params = new URLSearchParams({
            q: byId("document-query").value,
            offset: String(offset),
            limit: String(pageSize)
        });

        const records = await api(
            "?" + params
        );

        list.replaceChildren();

        hasNext = records.length === pageSize;

        for (const record of records) {

            const li = document.createElement("li");

            const button =
                document.createElement("button");

            button.type = "button";

            button.className = "btn btn-secondary";

            button.textContent =
                record.title + " — " + record.status;

            button.addEventListener("click", () => {
                run(async () => {
                    const result = await api(
                        "/" + record.id
                    );

                    render(result);
                });
            });

            li.append(button);

            list.append(li);
        }

        if (!records.length) {
            list.textContent = "No documents found.";
        }
    }


    // ========================================
    // REQUEST EXECUTION GUARD
    // ========================================

    async function run(action) {

        if (busy) return;

        busy = true;

        feedback.textContent = "";

        try {

            await action();

        } catch (error) {

            feedback.textContent = error.message;

        } finally {

            busy = false;

            prev.disabled = offset === 0;

            next.disabled = !hasNext;
        }
    }


    // ========================================
    // SEARCH
    // ========================================

    byId("document-search").addEventListener(
        "submit",
        (event) => {

            event.preventDefault();

            run(async () => {
                offset = 0;
                await refresh();
            });
        }
    );


    // ========================================
    // PAGINATION
    // ========================================

    prev.addEventListener("click", () => {

        run(async () => {

            offset = Math.max(
                0,
                offset - pageSize
            );

            await refresh();
        });
    });

    next.addEventListener("click", () => {

        run(async () => {

            offset += pageSize;

            await refresh();
        });
    });


    // ========================================
    // NEW DOCUMENT
    // ========================================

    byId("document-new").addEventListener(
        "click",
        () => {
            run(async () => render(null));
        }
    );


    // ========================================
    // CREATE DOCUMENT OR NEW VERSION
    // ========================================

    form.addEventListener("submit", (event) => {

        event.preventDefault();

        run(async () => {

            const data = Object.fromEntries(
                fields.map((field) => [
                    field,
                    form.elements[field].value.trim()
                    || null
                ])
            );

            if (current) {

                data.supersedes_id =
                    current.versions[0].id;
            }

            const result = await api(
                current ? "/" + current.id : "",
                current ? "PUT" : "POST",
                data
            );

            render(result);

            offset = 0;

            await refresh();

            feedback.textContent =
                "Document metadata saved.";
        });
    });


    // ========================================
    // ARCHIVE DOCUMENT
    // ========================================

    archive.addEventListener("click", () => {

        run(async () => {

            if (
                !current
                || !window.confirm(
                    "Archive this document and retain all versions?"
                )
            ) {
                return;
            }

            const id = current.id;

            const query = new URLSearchParams({
                expected_version_id:
                    current.versions[0].id
            });

            await api(
                "/" + id + "?" + query,
                "DELETE"
            );

            render(
                await api("/" + id)
            );

            await refresh();

            feedback.textContent =
                "Document archived. History retained.";
        });
    });


    // ========================================
    // INITIALIZE
    // ========================================

    render(null);

    run(refresh);

})();
