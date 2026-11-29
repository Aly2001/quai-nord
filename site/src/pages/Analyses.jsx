// =====================================================================
//  ANALYSES : l'enquête, racontée en chapitres. Chaque chapitre suit le même rythme :
//  la question, le graphique, la réponse, ce que ça a changé dans le modèle, et la méthode (dépliable).
//  Les chiffres viennent de site/public/donnees/pages.json (exporter_pages.py), recalculé chaque nuit,
//  toujours sur des retards CONSTATÉS.
// =====================================================================
import { Link } from "react-router-dom";
import { useTitrePage } from "../components/titrePage";
import { BarresH, BarresJours } from "../components/Graphiques";
import { usePages, nombre, pourcent, dateCourte, etapesDuModele } from "../data/pages";
import "../components/Graphiques.css";
import "./Prediction.css";
import "./Analyses.css";

const PORTFOLIO = "https://alykeita.com";
const GITHUB = "https://github.com/Aly2001/quai-nord";

export default function Analyses() {
  useTitrePage("Enquête sur les retards des TER", "Une enquête en chapitres sur les retards des TER des Hauts-de-France : accumulation au fil du trajet, jours hors norme, effet domino, du modèle simple au réseau de neurones.");
  const p = usePages();
  const pret = p.etat === "pret";
  const pic = pret ? p.par_jour.reduce((m, j) => (!m || j.taux > m.taux ? j : m), null) : null;
  const premiere = pret ? p.par_position[0] : null;
  const derniere = pret ? p.par_position.at(-1) : null;
  const etapes = pret ? etapesDuModele(p.modele) : null;
  const domino = pret && p.domino.calme.taux !== null && p.domino.agite.taux !== null ? p.domino : null;
  return (
    <div className="constats">
      <p className="surtitre">Analyses</p>
      <h1 className="constats__titre">Enquête sur les retards des TER</h1>
      <p className="constats__signature">Une enquête d'Aly Keita, étudiant en M2 à l'EILCO, qui prend ce train tous les jours.
        {" "}<a href={PORTFOLIO} target="_blank" rel="noopener noreferrer">Portfolio</a>
        {" · "}<a href={GITHUB} target="_blank" rel="noopener noreferrer">GitHub</a></p>
      <p className="constats__chapo">Chaque chiffre vient des retards réellement constatés sur les TER des Hauts-de-France, jamais des prévisions. Mis à jour chaque nuit.</p>
      {p.etat === "chargement" && <p className="modele__note">Chargement des chiffres…</p>}
      {p.etat === "absent" && <p className="modele__note">Les chiffres de la nuit ne sont pas encore disponibles.</p>}

      {pret && (<>
        <div className="constats__chiffres">
          <Chiffre valeur={nombre(p.passages)} texte="passages en gare" />
          <Chiffre valeur={String(p.journees)} texte="journées complètes" />
          <Chiffre valeur={pourcent(p.taux_perturbe)} texte="perturbés (5 min ou plus, ou supprimés)" />
          <Chiffre valeur={pourcent(p.taux_supprime)} texte="supprimés" />
        </div>

        <Chapitre sombre numero={1} titre="Le retard s'accumule" question="Où naît le retard d'un train ?"
                  reponse={`Rarement au départ. À la première gare, ${pourcent(premiere.taux)} des passages sont perturbés ; en fin de trajet (${derniere.tranche} gare), ${pourcent(derniere.taux)}. Le retard se construit gare après gare.`}
                  modele="la position de la gare dans le trajet devient une de ses entrées."
                  methode="Les passages sont groupés selon leur rang dans le trajet du train. Perturbé : 5 min de retard ou plus, ou supprimé. Seules les journées complètes comptent.">
          <BarresH sombre lignes={p.par_position.map((x) => ({ nom: x.tranche, valeur: x.taux, texte: pourcent(x.taux) }))} />
        </Chapitre>

        {pic && (
          <Chapitre numero={2} titre="Les jours hors norme" question="Un seul jour peut-il tout fausser ?"
                    reponse={`Oui. Le ${pic.etiquette}, ${pourcent(pic.taux)} des passages ont été perturbés, contre ${pourcent(p.taux_perturbe)} en moyenne. Et il faut plusieurs jours pour revenir à la normale.`}
                    modele="on le juge toujours sur des jours qu'il n'a jamais vus."
                    methode="La part de passages perturbés, calculée jour par jour sur toutes les lignes.">
            <BarresJours jours={p.par_jour} description="La part des passages perturbés, jour par jour" />
          </Chapitre>
        )}

        {domino && (
          <Chapitre numero={3} titre="L'effet domino" question="Un mauvais matin annonce-t-il une mauvaise journée ?"
                    reponse={`Oui. Quand la ligne allait bien, ${pourcent(domino.calme.taux)} des trains suivants sont perturbés ; quand elle avait déjà des problèmes, ${pourcent(domino.agite.taux)}.`}
                    modele="c'est l'idée du réseau de neurones : lire les 20 derniers trains de la ligne avant de prédire."
                    methode={`Pour chaque train, la part de trains perturbés sur sa ligne depuis le matin, connue 30 min avant son départ. Ligne « calme » : moins de ${domino.seuils.calme * 100} % ; « agitée » : ${domino.seuils.agite * 100} % ou plus. ${nombre(domino.calme.passages)} et ${nombre(domino.agite.passages)} passages.`}>
            <div className="constats__duo">
              <p className="constats__calme"><strong>{pourcent(domino.calme.taux)}</strong><small>ligne calme</small></p>
              <p className="constats__agite"><strong>{pourcent(domino.agite.taux)}</strong><small>ligne agitée</small></p>
            </div>
          </Chapitre>
        )}

        {etapes && (
          <Chapitre sombre numero={4} titre="Du modèle simple au réseau de neurones" question="Pourquoi un modèle plus compliqué ?"
                    reponse="Parce que l'effet domino se lit dans l'ordre des trains. Un seul chiffre ne dit pas si ça empire ; une mémoire qui lit les trains un par un, si."
                    modele="chaque chapitre est devenu une de ses entrées."
                    methode={`Gain : de combien l'erreur du modèle (score de Brier) baisse par rapport au simple taux de la ligne. Moyenne sur ${etapes.journees} ${etapes.reelles ? "journées réelles" : "nuits rejouées"}, toujours des jours que les modèles n'ont jamais vus.`}>
            <ol className="etapes">
              <Etape numero={1} nom="Régression logistique" gain={etapes.logistique}
                     texte="Voit chaque train seul : heure, ligne, jour, gare, météo." mais="Mais elle ignore comment se passe la journée." />
              <Etape numero={2} nom="+ l'état de la ligne" gain={etapes.etat}
                     texte="Un chiffre : la part de trains perturbés depuis le matin." mais="Mais un chiffre perd l'ordre : est-ce que ça empire ?" />
              <Etape numero={3} nom="Réseau de neurones (GRU)" gain={etapes.reseau} gagnant
                     texte="Lit les 20 derniers trains dans l'ordre, avec une mémoire." />
            </ol>
            <p className="etapes__note">gain sur le taux de la ligne, jours jamais vus</p>
            <SchemaReseau poids={etapes.poids} />
            <Link className="etapes__lien" to="/prediction">Le détail sur la page Prédiction →</Link>
          </Chapitre>
        )}

        <section className="modele__carte">
          <p className="surtitre">À suivre</p>
          <h2>L'heure et le jour de la semaine</h2>
          <p>Les heures de pointe pèsent plus. À confirmer sur la durée, avec la météo et les vacances.</p>
          <BarresH lignes={p.par_heure.map((x) => ({ nom: x.tranche, valeur: x.taux, texte: pourcent(x.taux) }))} />
          <BarresH lignes={p.par_jour_semaine.map((x) => ({ nom: x.jour, valeur: x.taux, texte: pourcent(x.taux) }))} />
        </section>

        <h2 className="constats__sous-titre">Leçons de méthode</h2>
        <Lecon titre="Les retards vont par paliers de 5 minutes" texte="La SNCF arrondit ses annonces : on prédit « 5 min ou plus », pas un nombre exact." />
        <Lecon titre="Compter les trains ou les passages ?" texte="Le même jeu de données donne deux taux différents : toujours dire ce que l'on compte." />
        <Lecon titre="Le piège des trains « survivants »" texte="Une journée n'est analysée que si la collecte a tourné sans interruption (sinon, elle est écartée)." />
        <Lecon titre="Une moyenne cache un groupe" texte="Sur la journée entière, on ne voit rien ; en découpant par ligne, jour et heure, un problème régulier apparaît." />
        <p className="modele__note">Journées complètes du {dateCourte(p.premiere)} au {dateCourte(p.derniere)} · calculé le {p.genere_le}.</p>
      </>)}
    </div>
  );
}

function Chiffre({ valeur, texte }) {
  return <p className="constats__chiffre"><strong>{valeur}</strong><small>{texte}</small></p>;
}

// Un chapitre : la question, le graphique, la réponse, ce que ça a changé dans le modèle, la méthode (dépliable)
export function Chapitre({ numero, titre, question, reponse, modele, methode, sombre, children }) {
  return (
    <section className={sombre ? "modele__carte modele__carte--sombre chapitre" : "modele__carte chapitre"}>
      <p className={sombre ? "surtitre surtitre--vert" : "surtitre"}>Chapitre {numero}</p>
      <h2>{titre}</h2>
      <p className="chapitre__question">{question}</p>
      {children}
      <p className="chapitre__reponse">{reponse}</p>
      <p className="chapitre__modele"><span aria-hidden="true">→ </span>Pour le modèle : {modele}</p>
      {methode && (
        <details className="chapitre__methode">
          <summary>Comment je l'ai mesuré</summary>
          <p>{methode}</p>
        </details>
      )}
    </section>
  );
}

function Etape({ numero, nom, texte, mais, gain, gagnant }) {
  return (
    <li className={gagnant ? "etape etape--gagnant" : "etape"}>
      <span className="etape__numero">{numero}</span>
      <div><strong>{nom}</strong>{texte}{mais && <span className="etape__mais">{mais}</span>}</div>
      <span className="etape__gain">{gain === null ? "–" : `≈ ${pourcent(gain)}`}</span>
    </li>
  );
}

// Le schéma du réseau : les 20 trains entrent un par un dans la mémoire (GRU), rejoints par la fiche du train,
// puis 32 neurones et la sortie (le risque). Rouge = train perturbé (exemple).
const EXEMPLE = [0, 0, 1, 0, 0, 1, 1, 0, 1, 1];
function SchemaReseau({ poids }) {
  const x = (i) => 8 + i * 15 + (i >= 5 ? 21 : 0);
  return (
    <svg className="schema-reseau" viewBox="0 0 340 300" role="img"
         aria-label="Schéma du réseau : les 20 derniers trains entrent dans la mémoire GRU, rejoints par la fiche du train, puis 32 neurones et le risque en pourcentage">
      <text x="8" y="14" className="schema-reseau__clair">Les 20 derniers trains de la ligne, dans l'ordre</text>
      {EXEMPLE.map((r, i) => <rect key={i} x={x(i)} y="22" width="12" height="16" rx="2" fill={r ? "#E4572E" : "#3A4C78"} />)}
      <text x="88" y="34" className="schema-reseau__doux">…</text>
      <path d="M14 40 V58 M44 40 V58 M74 40 V58 M125 40 V58 M170 40 V58" stroke="#5B6C94" />
      {[14, 44, 74, 125, 170].map((cx) => <circle key={cx} cx={cx} cy="70" r="11" fill="#22305A" stroke="#7FE0A8" strokeWidth="1.2" />)}
      <path d="M25 70 H33 M55 70 H63 M85 70 H114 M136 70 H159" stroke="#7FE0A8" strokeWidth="1.5" />
      <text x="8" y="98" className="schema-reseau__vert">GRU · une mémoire, train après train</text>
      <path d="M181 70 C 196 70, 196 112, 134 146" stroke="#7FE0A8" strokeWidth="1.5" fill="none" />
      <rect x="200" y="112" width="132" height="54" rx="8" fill="#1B2A4E" stroke="#5B6C94" />
      <text x="208" y="128" className="schema-reseau__blanc">Fiche du train</text>
      <text x="208" y="142" className="schema-reseau__doux">ligne · heure · jour</text>
      <text x="208" y="155" className="schema-reseau__doux">gare · pluie · vent</text>
      <path d="M200 145 C 170 145, 150 152, 134 152" stroke="#5B6C94" strokeWidth="1.5" fill="none" />
      <rect x="62" y="140" width="72" height="24" rx="6" fill="#2A3A63" />
      <text x="98" y="156" textAnchor="middle" className="schema-reseau__blanc">50 nombres</text>
      {[30, 60, 90, 120, 150, 180].map((cx) => (
        <g key={cx}>
          <path d={`M98 164 L${cx} 200 M${cx} 200 L110 252`} stroke="#3D5080" strokeWidth="0.6" />
          <circle cx={cx} cy="200" r="8" fill="#22305A" stroke="#F2C230" strokeWidth="1.2" />
        </g>
      ))}
      <text x="196" y="204" className="schema-reseau__jaune">32 neurones</text>
      <circle cx="110" cy="256" r="11" fill="#2E9E6A" />
      <path d="M121 256 H160" stroke="#2E9E6A" strokeWidth="1.5" />
      <rect x="162" y="244" width="70" height="24" rx="6" fill="#2E9E6A" />
      <text x="197" y="260" textAnchor="middle" className="schema-reseau__blanc">risque en %</text>
      <text x="8" y="290" className="schema-reseau__doux">{poids ? `${nombre(poids)} poids appris · ` : ""}il ne voit jamais le retard du train qu'il prédit</text>
    </svg>
  );
}

function Lecon({ titre, texte }) {
  return <p className="constats__lecon"><strong>{titre}</strong><span>{texte}</span></p>;
}
