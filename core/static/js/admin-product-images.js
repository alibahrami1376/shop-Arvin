/**
 * Admin product images: live preview + optional Cropper.js crop
 * (original file inputs stay intact; crop blobs go to hidden crop fields).
 */
(function () {
  function fileToURL(file) {
    return file ? URL.createObjectURL(file) : "";
  }

  function bindCropper(opts) {
    var sourceInput = document.querySelector(opts.sourceSelector);
    var cropInput = document.querySelector(opts.cropSelector);
    var stage = document.querySelector(opts.stageSelector);
    var img = document.querySelector(opts.imgSelector);
    var applyBtn = document.querySelector(opts.applySelector);
    var resetBtn = document.querySelector(opts.resetSelector);
    var statusEl = document.querySelector(opts.statusSelector);
    var previewImg = document.querySelector(opts.previewSelector);
    var previewEmpty = document.querySelector(opts.previewEmptySelector);
    var existingBtn = document.querySelector(opts.existingSelector);
    var missingEl = document.querySelector(opts.missingSelector);
    var cropper = null;

    if (!sourceInput || !cropInput || !stage || !img) {
      return;
    }
    if (typeof Cropper === "undefined") {
      // The crop library comes from another site; say so instead of failing silently.
      if (missingEl) missingEl.hidden = false;
      if (existingBtn) existingBtn.disabled = true;
      return;
    }

    function destroyCropper() {
      if (cropper) {
        cropper.destroy();
        cropper = null;
      }
    }

    function setStatus(text) {
      if (statusEl) statusEl.textContent = text || "";
    }

    function startCropper(url) {
      destroyCropper();
      cropInput.value = "";
      img.src = url;
      stage.hidden = false;
      setStatus("محدوده برش را انتخاب کنید (اختیاری)، سپس «اعمال برش» را بزنید.");
      cropper = new Cropper(img, {
        aspectRatio: opts.aspectRatio,
        viewMode: 1,
        autoCropArea: 0.9,
        background: false,
        responsive: true,
      });
    }

    if (existingBtn) {
      existingBtn.addEventListener("click", function () {
        // The saved original, so a new crop never starts from an old crop.
        startCropper(existingBtn.getAttribute("data-src"));
        stage.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    }

    sourceInput.addEventListener("change", function () {
      var file = sourceInput.files && sourceInput.files[0];
      if (!file) {
        destroyCropper();
        cropInput.value = "";
        stage.hidden = true;
        setStatus("");
        return;
      }
      var url = fileToURL(file);
      startCropper(url);
      if (previewImg) {
        previewImg.src = url;
        previewImg.hidden = false;
      }
      if (previewEmpty) previewEmpty.hidden = true;
      var cardImg = document.getElementById("js-preview-card-img");
      var cardEmpty = document.getElementById("js-preview-card-empty");
      if (cardImg) {
        cardImg.src = url;
        cardImg.hidden = false;
      }
      if (cardEmpty) cardEmpty.hidden = true;
    });

    if (applyBtn) {
      applyBtn.addEventListener("click", function () {
        if (!cropper) return;
        var canvas = cropper.getCroppedCanvas({
          width: opts.outputWidth,
          height: opts.outputHeight,
          imageSmoothingEnabled: true,
          imageSmoothingQuality: "high",
        });
        if (!canvas) return;
        canvas.toBlob(
          function (blob) {
            if (!blob) return;
            var croppedName = "crop-" + (opts.name || "image") + ".jpg";
            var croppedFile = new File([blob], croppedName, { type: "image/jpeg" });
            var dt = new DataTransfer();
            dt.items.add(croppedFile);
            cropInput.files = dt.files;
            var previewURL = URL.createObjectURL(blob);
            if (previewImg) {
              previewImg.src = previewURL;
              previewImg.hidden = false;
            }
            if (previewEmpty) previewEmpty.hidden = true;
            var cardImg = document.getElementById("js-preview-card-img");
            var cardEmpty = document.getElementById("js-preview-card-empty");
            if (cardImg) {
              cardImg.src = previewURL;
              cardImg.hidden = false;
            }
            if (cardEmpty) cardEmpty.hidden = true;
            setStatus("برش اعمال شد. فایل اصلی جداگانه ذخیره می‌شود.");
          },
          "image/jpeg",
          0.92
        );
      });
    }

    if (resetBtn) {
      resetBtn.addEventListener("click", function () {
        cropInput.value = "";
        if (cropper) cropper.reset();
        var file = sourceInput.files && sourceInput.files[0];
        if (file && previewImg) {
          previewImg.src = fileToURL(file);
        }
        setStatus("برش لغو شد؛ در صورت ذخیره، از فایل اصلی استفاده می‌شود.");
      });
    }
  }

  function initGallerySort() {
    var list = document.getElementById("js-gallery-sort-list");
    var form = document.getElementById("js-gallery-reorder-form");
    var idsInput = document.getElementById("js-gallery-image-ids");
    if (!list || !form || !idsInput) return;

    var dragEl = null;
    list.querySelectorAll(".js-gallery-item").forEach(function (item) {
      item.setAttribute("draggable", "true");
      item.addEventListener("dragstart", function (e) {
        dragEl = item;
        item.classList.add("is-dragging");
        e.dataTransfer.effectAllowed = "move";
      });
      item.addEventListener("dragend", function () {
        item.classList.remove("is-dragging");
        dragEl = null;
      });
      item.addEventListener("dragover", function (e) {
        e.preventDefault();
        var target = e.currentTarget;
        if (!dragEl || dragEl === target) return;
        var rect = target.getBoundingClientRect();
        var before = e.clientY < rect.top + rect.height / 2;
        list.insertBefore(dragEl, before ? target : target.nextSibling);
      });
    });

    form.addEventListener("submit", function () {
      var ids = Array.prototype.map.call(
        list.querySelectorAll(".js-gallery-item"),
        function (el) {
          return el.getAttribute("data-id");
        }
      );
      idsInput.value = ids.join(",");
    });
  }

  function syncBothPreviews(file) {
    var detailImg = document.getElementById("js-preview-detail-img");
    var detailEmpty = document.getElementById("js-preview-detail-empty");
    var cardImg = document.getElementById("js-preview-card-img");
    var cardEmpty = document.getElementById("js-preview-card-empty");
    if (!file) return;
    var url = fileToURL(file);
    [detailImg, cardImg].forEach(function (img) {
      if (!img) return;
      img.src = url;
      img.hidden = false;
    });
    [detailEmpty, cardEmpty].forEach(function (el) {
      if (el) el.hidden = true;
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    var mainInput = document.getElementById("id_image");
    if (mainInput) {
      mainInput.addEventListener("change", function () {
        var file = mainInput.files && mainInput.files[0];
        syncBothPreviews(file);
      });
    }

    bindCropper({
      sourceSelector: "#id_image",
      cropSelector: "#id_image_crop",
      stageSelector: "#js-crop-detail-stage",
      imgSelector: "#js-crop-detail-img",
      applySelector: "#js-crop-detail-apply",
      resetSelector: "#js-crop-detail-reset",
      statusSelector: "#js-crop-detail-status",
      previewSelector: "#js-preview-detail-img",
      previewEmptySelector: "#js-preview-detail-empty",
      existingSelector: "#js-crop-existing",
      missingSelector: "#js-crop-missing",
      aspectRatio: 3 / 4,
      outputWidth: 1080,
      outputHeight: 1440,
      name: "detail",
    });

    initGallerySort();
  });
})();
