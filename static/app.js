(() => {
    const menuButton = document.querySelector(".mobile-menu");
    const sidebar = document.querySelector(".sidebar");
    const backdrop = document.querySelector("[data-sidebar-close]");

    if (menuButton && sidebar && backdrop) {
        const closeMenu = (restoreFocus) => {
            sidebar.classList.remove("is-open");
            backdrop.classList.remove("is-visible");
            document.body.classList.remove("menu-open");
            menuButton.setAttribute("aria-expanded", "false");
            menuButton.setAttribute("aria-label", "Open navigation");
            if (restoreFocus) menuButton.focus();
        };

        menuButton.addEventListener("click", () => {
            const isOpen = sidebar.classList.toggle("is-open");
            backdrop.classList.toggle("is-visible", isOpen);
            document.body.classList.toggle("menu-open", isOpen);
            menuButton.setAttribute("aria-expanded", String(isOpen));
            menuButton.setAttribute("aria-label", isOpen ? "Close navigation" : "Open navigation");
            if (isOpen) sidebar.querySelector(".nav-link")?.focus();
        });

        backdrop.addEventListener("click", () => closeMenu(true));
        sidebar.querySelectorAll(".nav-link").forEach((link) => {
            link.addEventListener("click", () => closeMenu(false));
        });
        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && sidebar.classList.contains("is-open")) {
                closeMenu(true);
            }
        });
        window.addEventListener("resize", () => {
            if (window.innerWidth > 760 && sidebar.classList.contains("is-open")) {
                closeMenu(false);
            }
        });
    }

    const search = document.querySelector("[data-table-search]");
    const status = document.getElementById("search-status");
    if (search && status) {
        const rows = Array.from(document.querySelectorAll("tbody tr"));
        search.addEventListener("input", () => {
            const query = search.value.trim().toLocaleLowerCase();
            let matches = 0;
            rows.forEach((row) => {
                const isEmptyState = row.querySelector(".empty") !== null;
                const visible = !query || (!isEmptyState && row.textContent.toLocaleLowerCase().includes(query));
                row.hidden = !visible;
                if (visible && !isEmptyState) matches += 1;
            });

            if (!query) {
                status.textContent = "";
            } else if (matches) {
                status.textContent = `${matches} matching record${matches === 1 ? "" : "s"}.`;
            } else {
                status.textContent = "No matching records on this page.";
            }
        });
        search.addEventListener("keydown", (event) => {
            if (event.key === "Escape") {
                search.value = "";
                search.dispatchEvent(new Event("input", { bubbles: true }));
            }
        });
    }
})();
