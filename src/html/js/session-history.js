const restoreSessionHistoryColumns = (() => {
    const button = document.getElementById("session-history-button");
    const dialog = document.getElementById("session-history");
    const closeButton = document.getElementById("session-history-close");
    const scroll = document.getElementById("session-history-scroll");
    const grid = document.getElementById("session-history-grid");
    const status = document.getElementById("session-history-status");
    const end = document.getElementById("session-history-end");
    const retry = document.getElementById("session-history-retry");
    const layoutButtons = dialog.querySelectorAll("[data-session-history-columns]");
    const dateFormat = new Intl.DateTimeFormat("ja-JP", {dateStyle: "short", timeStyle: "short"});
    const layoutSaveError = "列数の設定を保存できませんでした。";
    const nearbyCards = new Set();
    const requestedPreviews = new WeakMap();
    let loadingPreviews = false;
    let view = null;
    let layoutSelected = false;
    let layoutSave = Promise.resolve();

    const previewObserver = new IntersectionObserver(entries => {
        for (const {target, isIntersecting} of entries) {
            if (isIntersecting) {
                nearbyCards.add(target);
            } else {
                nearbyCards.delete(target);
            }
        }
        void loadPreviews();
    }, {root: scroll, rootMargin: "100px 0px"});

    const pageObserver = new IntersectionObserver(entries => {
        if (entries.some(entry => entry.isIntersecting)) void loadPage();
    }, {root: scroll, rootMargin: "0px 0px 8px"});

    button.addEventListener("click", () => {
        if (dialog.open || !window.pywebview?.api || document.getElementById("progress-modal").style.display === "block") {
            return;
        }
        view = {nextOffset: 0, loading: false, opening: false, editor: null};
        retry.hidden = true;
        retry.disabled = false;
        showStatus("");
        dialog.showModal();
        scroll.scrollTop = 0;
        void loadPage();
    });

    closeButton.addEventListener("click", () => dialog.close());
    retry.addEventListener("click", () => void loadPage());
    for (const layoutButton of layoutButtons) {
        layoutButton.addEventListener("click", () => selectColumns(layoutButton.dataset.sessionHistoryColumns));
    }
    dialog.addEventListener("cancel", event => {
        if (view?.opening || view?.editor) {
            event.preventDefault();
            if (!view.editor?.saving) view.editor?.finish();
        }
    });
    dialog.addEventListener("click", event => {
        if (event.target === dialog && !view?.opening && !view?.editor?.saving) dialog.close();
    });
    dialog.addEventListener("close", () => {
        view = null;
        pageObserver.disconnect();
        previewObserver.disconnect();
        nearbyCards.clear();
        grid.replaceChildren();
    });

    function selectColumns(columns) {
        layoutSelected = true;
        setColumns(columns);
        layoutSave = layoutSave.then(async () => {
            if (grid.dataset.columns !== columns) return;
            const saved = await pywebview.api.api_set_session_history_columns(Number(columns));
            if (!saved) throw new Error(layoutSaveError);
            if (status.textContent === layoutSaveError) showStatus("");
        }).catch(() => {
            if (dialog.open && grid.dataset.columns === columns) showStatus(layoutSaveError);
        });
    }

    function setColumns(columns) {
        if (grid.dataset.columns === columns) return;
        const viewportTop = scroll.getBoundingClientRect().top;
        const anchor = Array.from(grid.children).find(card => card.getBoundingClientRect().bottom > viewportTop);
        const previousTop = anchor?.getBoundingClientRect().top;
        grid.dataset.columns = columns;
        for (const layoutButton of layoutButtons) {
            layoutButton.setAttribute("aria-pressed", String(layoutButton.dataset.sessionHistoryColumns === columns));
        }
        if (anchor) scroll.scrollTop += anchor.getBoundingClientRect().top - previousTop;
        void loadPreviews();
    }

    function showStatus(message) {
        status.textContent = message;
        status.hidden = !message;
    }

    function watchNextPage() {
        if (dialog.open && view && !view.loading && !view.opening && view.nextOffset !== null && retry.hidden) {
            pageObserver.observe(end);
        }
    }

    async function loadPage() {
        const activeView = view;
        if (!dialog.open || !activeView || activeView.loading || activeView.opening || activeView.nextOffset === null) return;
        const offset = activeView.nextOffset;
        pageObserver.unobserve(end);
        activeView.loading = true;
        retry.disabled = true;
        showStatus(offset === 0 ? "セッションを読み込み中…" : "");
        try {
            const page = await pywebview.api.api_list_sessions(offset);
            if (view !== activeView || !dialog.open) return;
            const cards = page.sessions.map(createCard);
            grid.append(...cards);
            for (const card of cards) {
                if (Number(card.dataset.imageCount) > 0) previewObserver.observe(card);
            }
            activeView.nextOffset = page.next_offset;
            retry.hidden = true;
            if (!activeView.opening) showStatus(grid.childElementCount ? "" : "保存済みのセッションはありません。");
        } catch {
            if (view !== activeView || !dialog.open) return;
            if (!activeView.opening) showStatus("セッション一覧を読み込めませんでした。");
            retry.hidden = false;
        } finally {
            activeView.loading = false;
            if (view === activeView && dialog.open) {
                retry.disabled = false;
                watchNextPage();
            }
        }
    }

    function createCard(session) {
        const card = document.createElement("div");
        card.className = "session-history-card";
        card.dataset.filename = session.filename;
        card.dataset.imageCount = String(session.image_count);

        const heading = document.createElement("span");
        heading.className = "session-history-card-heading";
        const title = document.createElement("button");
        title.type = "button";
        title.className = "session-history-card-title";
        title.addEventListener("click", () => void openSession(session.filename));
        const input = document.createElement("input");
        input.type = "text";
        input.className = "session-history-name-input";
        input.setAttribute("aria-label", "セッション名");
        input.title = "Enterで保存、Escでキャンセル";
        input.hidden = true;
        heading.append(title, input);
        if (session.is_current) {
            card.classList.add("is-current");
            title.setAttribute("aria-current", "true");
            const badge = document.createElement("span");
            badge.className = "session-history-current";
            badge.textContent = "表示中";
            heading.append(badge);
        }
        const editButton = document.createElement("button");
        editButton.type = "button";
        editButton.className = "session-history-edit-name";
        heading.append(editButton);

        const date = document.createElement("span");
        date.className = "session-history-card-meta";

        const previews = document.createElement("span");
        previews.className = "session-history-previews";
        previews.setAttribute("aria-hidden", "true");
        previews.textContent = session.image_count ? "" : "生成画像なし";
        card.append(heading, date, previews);
        updateCardDetails();

        editButton.addEventListener("click", () => {
            const activeView = view;
            if (!activeView || activeView.opening || activeView.editor?.saving) return;
            if (!input.hidden) {
                void saveName();
                return;
            }
            activeView.editor?.finish(false);
            activeView.editor = {saving: false, finish: finishEditing};
            input.value = typeof session.name === "string" ? session.name : "";
            input.setCustomValidity("");
            title.hidden = true;
            input.hidden = false;
            setEditButton("✓", "セッション名を保存");
            input.focus({preventScroll: true});
            input.select();
        });

        input.addEventListener("input", () => input.setCustomValidity(""));
        input.addEventListener("keydown", event => {
            if (event.isComposing || event.keyCode === 229 || !["Enter", "Escape"].includes(event.key)) return;
            event.preventDefault();
            event.stopPropagation();
            if (event.key === "Enter") {
                void saveName();
            } else if (!view?.editor?.saving) {
                finishEditing();
            }
        });

        function setEditButton(icon, label) {
            editButton.textContent = icon;
            editButton.title = label;
            editButton.setAttribute("aria-label", label);
        }

        function updateCardDetails() {
            const name = typeof session.name === "string" ? session.name.trim() : "";
            title.textContent = name || "名前なし";
            title.title = title.textContent;
            date.textContent = `${dateFormat.format(new Date(session.saved_at || session.created_at))} · ${session.image_count}枚`;
            setEditButton("✎", `「${title.textContent}」の名前を編集`);
        }

        function finishEditing(restoreFocus = true) {
            view.editor = null;
            input.hidden = true;
            title.hidden = false;
            updateCardDetails();
            if (restoreFocus) editButton.focus({preventScroll: true});
        }

        async function saveName() {
            const activeView = view;
            const editor = activeView?.editor;
            if (!editor || editor.saving || activeView.opening) return;
            const name = input.value.trim();
            if (name === (session.name ?? "")) {
                finishEditing();
                return;
            }
            editor.saving = true;
            input.readOnly = true;
            input.setCustomValidity("");
            editButton.disabled = true;
            closeButton.disabled = true;
            let result;
            try {
                result = await pywebview.api.api_rename_session(session.filename, name);
            } catch {
                result = null;
            } finally {
                editor.saving = false;
                input.readOnly = false;
                editButton.disabled = false;
                closeButton.disabled = false;
            }
            if (result?.current_name !== undefined) setSessionName(result.current_name);
            if (view !== activeView || !dialog.open) return;
            if (!result?.success) {
                input.setCustomValidity("セッション名を保存できませんでした。もう一度お試しください。");
                input.focus({preventScroll: true});
                input.reportValidity();
                return;
            }
            session.name = result.name;
            session.saved_at = result.saved_at;
            finishEditing(document.activeElement === input || document.activeElement === document.body);
        }

        return card;
    }

    async function loadPreviews() {
        if (loadingPreviews) return;
        loadingPreviews = true;
        try {
            while (dialog.open) {
                const layoutLimit = grid.dataset.columns === "2" ? 5 : 3;
                const limitFor = card => Math.min(layoutLimit, Number(card.dataset.imageCount));
                const card = Array.from(nearbyCards).find(candidate =>
                    candidate.isConnected && (requestedPreviews.get(candidate) ?? 0) < limitFor(candidate)
                );
                if (!card) break;
                const limit = limitFor(card);
                requestedPreviews.set(card, limit);
                const previews = card.querySelector(".session-history-previews");
                try {
                    const images = await pywebview.api.api_get_session_previews(card.dataset.filename, limit);
                    if (!dialog.open || !card.isConnected) continue;
                    if (!previews.childElementCount) previews.textContent = images.length ? "" : "プレビューなし";
                    for (const data of images.slice(previews.childElementCount)) {
                        const image = document.createElement("img");
                        image.alt = "";
                        image.decoding = "async";
                        image.src = `data:image/webp;base64,${data}`;
                        previews.append(image);
                    }
                } catch {
                    if (!previews.childElementCount) previews.textContent = "プレビューを読み込めませんでした";
                }
            }
        } finally {
            loadingPreviews = false;
        }
    }

    async function openSession(filename) {
        const activeView = view;
        if (!activeView || activeView.opening || activeView.editor?.saving) return;
        pageObserver.unobserve(end);
        activeView.opening = true;
        closeButton.disabled = true;
        showStatus("セッションを開いています…");
        try {
            if (!await pywebview.api.api_open_session(filename)) {
                showStatus("セッションを開けませんでした。");
                return;
            }
            dialog.close();
        } catch {
            showStatus("セッションを開けませんでした。");
        } finally {
            activeView.opening = false;
            closeButton.disabled = false;
            watchNextPage();
        }
    }

    return columns => {
        if (!layoutSelected && (columns === 2 || columns === 3)) setColumns(String(columns));
    };
})();
