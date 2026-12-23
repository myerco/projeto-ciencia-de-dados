/* DataLab — interações leves do portal (sem dependências externas). */
(function () {
  "use strict";

  var navToggle = document.querySelector(".nav-toggle");
  var nav = document.querySelector("#menu-principal");

  function closeMenu() {
    if (!navToggle || !nav) {
      return;
    }
    navToggle.setAttribute("aria-expanded", "false");
    navToggle.setAttribute("aria-label", "Abrir menu de navegação");
    nav.classList.remove("is-open");
  }

  if (navToggle && nav) {
    navToggle.addEventListener("click", function () {
      var isOpen = navToggle.getAttribute("aria-expanded") === "true";
      navToggle.setAttribute("aria-expanded", String(!isOpen));
      navToggle.setAttribute("aria-label", isOpen ? "Abrir menu de navegação" : "Fechar menu de navegação");
      nav.classList.toggle("is-open", !isOpen);
    });

    nav.addEventListener("click", function (event) {
      if (event.target.closest("a")) {
        closeMenu();
      }
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        closeMenu();
      }
    });
  }

  document.querySelectorAll(".copy-button").forEach(function (button) {
    button.addEventListener("click", function () {
      var text = button.getAttribute("data-copy") || "";
      var originalLabel = button.textContent;
      var finish = function (message) {
        button.textContent = message;
        button.classList.toggle("is-copied", message === "Copiado!");
        window.setTimeout(function () {
          button.textContent = originalLabel;
          button.classList.remove("is-copied");
        }, 1800);
      };

      var fallbackCopy = function () {
        // Alternativa para contextos sem a API Clipboard ou quando ela é negada.
        var helper = document.createElement("textarea");
        helper.value = text;
        helper.className = "copy-helper";
        helper.setAttribute("readonly", "");
        document.body.appendChild(helper);
        helper.select();
        var copied = false;
        try {
          copied = document.execCommand("copy");
        } catch (error) {
          copied = false;
        }
        document.body.removeChild(helper);
        return copied;
      };

      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(
          function () {
            finish("Copiado!");
          },
          function () {
            finish(fallbackCopy() ? "Copiado!" : "Selecione o texto");
          }
        );
      } else {
        finish(fallbackCopy() ? "Copiado!" : "Selecione o texto");
      }
    });
  });

  var yearElement = document.querySelector("[data-year]");
  if (yearElement) {
    yearElement.textContent = String(new Date().getFullYear());
  }
})();
