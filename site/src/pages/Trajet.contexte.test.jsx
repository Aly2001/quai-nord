// Ce que Nora reçoit sur un train : l'état en direct d'abord, et le bon train pour le risque
import { expect, test } from "vitest";
import { contexteNora } from "./Trajet";

const train = (numero, ligne) => ({ train: { transport: "TER", numero, ligne } });
const amiens = { troncons: [train("16352", "K16")], heure: "12:23", gareDepart: "Amiens", arrivee: "13:36",
                 gareArrivee: "Paris Gare du Nord", correspondance: null };
const calais = { troncons: [train("844820", "K71"), train("846417", "K52")], heure: "11:29", gareDepart: "Calais Ville",
                 arrivee: "13:37", gareArrivee: "Dunkerque", correspondance: { gare: "Hazebrouck", attente: 47 } };
const risque = { n: 230, source: "ce train" };
const eleve = { mot: "Élevé" };

test("un retard annoncé est donné à Nora", () => {
  const texte = contexteNora(amiens, "2026-12-10", risque, 53, eleve, null, null, { depart: 600, arrivee: 600 });
  expect(texte).toContain("État en direct : retard annoncé de 10 min au départ et de 10 min à l'arrivée.");
  expect(texte).toContain("Risque de perturbation estimé");
});

test("à l'heure, ou pas d'information en direct", () => {
  expect(contexteNora(amiens, "2026-12-10", risque, 53, eleve, null, null, { depart: 0, arrivee: 0 }))
    .toContain("État en direct : à l'heure pour l'instant.");
  expect(contexteNora(amiens, "2026-12-10", risque, 53, eleve)).not.toContain("État en direct");
});

test("avec correspondance, Nora sait que le risque est celui du 2e train", () => {
  const texte = contexteNora(calais, "2026-12-10", risque, 54, eleve);
  expect(texte).toContain("Le risque donné ci-dessous est celui du 2e train (TER 846417, ligne K52, depuis Hazebrouck).");
});
