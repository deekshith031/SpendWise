// main.js — students will add JavaScript here as features are built

// "See how it works" video modal (landing page)
document.addEventListener("DOMContentLoaded", () => {
    const modal = document.getElementById("how-it-works-modal");
    const openBtn = document.querySelector("[data-video-open]");
    if (!modal || !openBtn) return;

    const media = modal.querySelector(".video-modal-media");
    const placeholder = modal.querySelector("[data-video-placeholder]");
    const closeBtn = modal.querySelector(".video-modal-close");

    // Build a player for the URL in data-video-src (empty → placeholder).
    function createPlayer(src) {
        if (/\.(mp4|webm|ogg)(\?.*)?$/i.test(src)) {
            const video = document.createElement("video");
            video.src = src;
            video.controls = true;
            video.autoplay = true;
            video.playsInline = true;
            return video;
        }
        const iframe = document.createElement("iframe");
        iframe.src = src + (src.includes("?") ? "&" : "?") + "autoplay=1";
        iframe.title = "How SpendWise works";
        iframe.allow = "autoplay; fullscreen; picture-in-picture";
        iframe.allowFullscreen = true;
        return iframe;
    }

    function openModal() {
        const src = (modal.dataset.videoSrc || "").trim();
        if (src) {
            placeholder.hidden = true;
            media.appendChild(createPlayer(src));
        } else {
            placeholder.hidden = false;
        }
        modal.hidden = false;
        document.body.style.overflow = "hidden";
        closeBtn.focus();
    }

    function closeModal() {
        // Removing the player stops and resets playback.
        media.querySelectorAll("iframe, video").forEach((el) => el.remove());
        modal.hidden = true;
        document.body.style.overflow = "";
        openBtn.focus();
    }

    openBtn.addEventListener("click", openModal);
    closeBtn.addEventListener("click", closeModal);

    // Click outside the card (on the dark backdrop) closes the modal.
    modal.addEventListener("click", (e) => {
        if (e.target === modal) closeModal();
    });

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && !modal.hidden) closeModal();
    });
});

// Ask before submitting forms marked data-confirm (e.g. deleting an expense).
// Without JavaScript the form still submits; it just skips the question.
document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            if (!confirm(form.dataset.confirm)) event.preventDefault();
        });
    });
});
