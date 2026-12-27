const menuToggle = document.querySelector(".menu-toggle");
const primaryMenu = document.querySelector(".primary-menu");

if (menuToggle && primaryMenu) {
	menuToggle.addEventListener("click", () => {
		const expanded = menuToggle.getAttribute("aria-expanded") === "true";
		menuToggle.setAttribute("aria-expanded", String(!expanded));
		primaryMenu.classList.toggle("is-open", !expanded);
	});

	document.addEventListener("keydown", (event) => {
		if (event.key === "Escape") {
			menuToggle.setAttribute("aria-expanded", "false");
			primaryMenu.classList.remove("is-open");
		}
	});
}