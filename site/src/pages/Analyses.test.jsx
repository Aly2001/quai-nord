import { test, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import Analyses, { Chapitre } from "./Analyses";

test("un chapitre : question, réponse, effet sur le modèle et méthode dépliable", () => {
  const html = renderToString(<Chapitre numero={1} titre="Le retard s'accumule" question="Où naît le retard d'un train ?"
    reponse="Rarement au départ." modele="la position devient une entrée." methode="Rang dans le trajet." />);
  for (const t of ["Chapitre <!-- -->1", "Où naît le retard d&#x27;un train ?", "Rarement au départ.",
                   "Pour le modèle : <!-- -->la position devient une entrée.", "Comment je l&#x27;ai mesuré", "<details"]) {
    expect(html).toContain(t);
  }
});

test("la page Analyses s'affiche sans erreur, avec la signature", () => {
  const html = renderToString(<MemoryRouter><Analyses /></MemoryRouter>);
  expect(html).toContain("Enquête sur les retards des TER");
  expect(html).toContain("https://alykeita.com");
});
