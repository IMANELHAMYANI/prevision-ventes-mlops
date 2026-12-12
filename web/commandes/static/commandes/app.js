/* Comportements : menu, filtres, formulaire, infobulles des graphiques, hors ligne, assistant en fenetre de discussion. */
(() => {
  "use strict";
  const csrf = () => document.querySelector("input[name=csrfmiddlewaretoken]")?.value || "";
  const nombre = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });

  /* --- menu lateral sur petit ecran */
  const laterale = document.getElementById("laterale");
  const boutonMenu = document.querySelector("[data-menu]");
  const voile = document.querySelector("[data-voile]");
  const basculerMenu = (ouvrir) => {
    laterale.classList.toggle("ouverte", ouvrir);
    voile.hidden = !ouvrir;
    boutonMenu.setAttribute("aria-expanded", String(ouvrir));
  };
  boutonMenu?.addEventListener("click", () => basculerMenu(!laterale.classList.contains("ouverte")));
  voile?.addEventListener("click", () => basculerMenu(false));

  /* --- filtres, impression, formulaire */
  document.querySelectorAll("form[data-auto]").forEach((f) => f.addEventListener("change", () => f.requestSubmit()));
  document.querySelectorAll("[data-imprimer]").forEach((b) => b.addEventListener("click", () => window.print()));
  document.querySelectorAll("[data-lie]").forEach((el) => el.addEventListener("input", () => {
    document.querySelectorAll(`[data-lie="${el.dataset.lie}"]`).forEach((autre) => { if (autre !== el) autre.value = el.value; });
  }));
  const formPrevision = document.getElementById("formulaire-prevision");
  formPrevision?.addEventListener("submit", () => {
    const b = formPrevision.querySelector("button[type=submit]");
    b.disabled = true;
    b.lastChild.textContent = " Calcul en cours…";
  });

  /* --- infobulle des graphiques */
  const NOMS = { "ventes-reelles": "Ventes réelles", prevision: "Prévision", "commande-conseillee": "Commande conseillée", "regle-actuelle": "Ancienne méthode" };
  const infobulle = document.getElementById("infobulle");
  document.querySelectorAll("[data-courbes]").forEach((svg) => {
    const ligne = svg.querySelector(".curseur-vertical");
    svg.querySelectorAll(".survol").forEach((zone) => {
      zone.addEventListener("mouseenter", () => {
        const d = zone.dataset;
        let html = `<strong>Semaine du ${d.semaine}</strong>`;
        for (const [cle, nom] of Object.entries(NOMS)) {
          const v = d[cle.replace(/-([a-z])/g, (_, c) => c.toUpperCase())];
          if (v !== undefined) html += `<span>${nom}<b>${nombre.format(Number(v)).replace(/\u202f/g, "\u00a0")}</b></span>`;
        }
        infobulle.innerHTML = html;
        infobulle.hidden = false;
        const centre = Number(zone.getAttribute("x")) + Number(zone.getAttribute("width")) / 2;
        ligne.setAttribute("x1", centre); ligne.setAttribute("x2", centre); ligne.setAttribute("visibility", "visible");
      });
      zone.addEventListener("mousemove", (e) => { infobulle.style.left = `${e.clientX}px`; infobulle.style.top = `${e.clientY}px`; });
    });
    svg.addEventListener("mouseleave", () => { infobulle.hidden = true; ligne.setAttribute("visibility", "hidden"); });
  });

  /* --- connexion de l'appareil et service worker */
  const bandeau = document.getElementById("bandeau-reseau");
  const majReseau = () => { if (bandeau) bandeau.hidden = navigator.onLine; };
  window.addEventListener("online", majReseau);
  window.addEventListener("offline", majReseau);
  majReseau();
  if ("serviceWorker" in navigator) window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));

  /* --- assistant : bulle + fenetre de discussion, conversation gardee pendant la visite */
  const chat = document.querySelector("[data-chat]");
  if (!chat) return;
  const fenetre = document.getElementById("chat-fenetre");
  const messages = document.getElementById("chat-messages");
  const saisie = document.getElementById("chat-saisie");
  const champ = document.getElementById("chat-question");
  const boutonChat = chat.querySelector("[data-basculer-chat]");
  const MEMOIRE = "assistant-conversation";
  const lire = (cle, defaut) => { try { return JSON.parse(sessionStorage.getItem(cle)) ?? defaut; } catch { return defaut; } };
  const ecrire = (cle, v) => { try { sessionStorage.setItem(cle, JSON.stringify(v)); } catch { /* stockage indisponible */ } };
  let historique = lire(MEMOIRE, []);

  function afficher(m) {
    const div = document.createElement("div");
    div.className = `bulle ${m.de === "moi" ? "bulle-utilisateur" : "bulle-assistant"}${m.inconnu ? " inconnu" : ""}`;
    div.textContent = m.texte;
    if (m.lien) {
      const a = document.createElement("a");
      a.href = m.lien; a.textContent = m.lienTexte;
      div.append(document.createElement("br"), a);
    }
    messages.append(div);
    messages.scrollTop = messages.scrollHeight;
  }
  historique.forEach(afficher);
  if (lire("assistant-vu", false)) chat.classList.add("vu");

  function ouvrir(etat) {
    fenetre.hidden = !etat;
    chat.classList.toggle("ouvert", etat);
    boutonChat.setAttribute("aria-expanded", String(etat));
    if (etat) {
      chat.classList.add("vu"); ecrire("assistant-vu", true);
      messages.scrollTop = messages.scrollHeight;
      setTimeout(() => champ.focus(), 50);
    }
    ecrire("assistant-ouvert", etat);
  }
  boutonChat.addEventListener("click", () => ouvrir(fenetre.hidden));
  chat.querySelector("[data-fermer-chat]").addEventListener("click", () => ouvrir(false));
  document.querySelectorAll("[data-ouvrir-chat]").forEach((b) => b.addEventListener("click", () => { basculerMenu(false); ouvrir(true); }));
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!fenetre.hidden) ouvrir(false);
    else if (laterale?.classList.contains("ouverte")) basculerMenu(false);
  });
  if (lire("assistant-ouvert", false)) ouvrir(true);

  function memoriser(m) { historique = [...historique, m].slice(-30); ecrire(MEMOIRE, historique); afficher(m); }

  async function demander(question) {
    memoriser({ de: "moi", texte: question });
    const attente = document.createElement("div");
    attente.className = "bulle bulle-assistant bulle-attente";
    attente.innerHTML = "<i></i><i></i><i></i>";
    messages.append(attente);
    messages.scrollTop = messages.scrollHeight;
    try {
      const r = await fetch(chat.dataset.url, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
        body: JSON.stringify({ question, magasin: document.body.dataset.magasin, semaine: document.body.dataset.semaine }),
      });
      const d = await r.json();
      attente.remove();
      memoriser({ de: "assistant", texte: d.texte, lien: d.lien, lienTexte: d.lien_texte, inconnu: d.source === "inconnu" });
    } catch {
      attente.remove();
      memoriser({ de: "assistant", texte: "Je ne peux pas répondre pour le moment. Vérifiez la connexion puis réessayez.", inconnu: true });
    }
  }
  saisie.addEventListener("submit", (e) => {
    e.preventDefault();
    const q = champ.value.trim();
    if (!q) return;
    champ.value = "";
    demander(q);
  });
  document.querySelectorAll("#chat-suggestions button").forEach((b) => b.addEventListener("click", () => demander(b.textContent.trim())));
})();
